"""Optional measured ILL D1A garnet benchmark. Supply trusted local GSAS-II and APS files."""
import argparse
import csv
from hashlib import sha256
from io import BytesIO
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCE = {
    'garnet.raw': 'fda21f37e3b560913e6056637f6ea89dfc4c1683bb35ac7b4f1406440ac4c269',
    'inst_d1a.prm': '97fa5e383b2511210559070e1f40d2c80734e8215557dc8b910b157ee94e44d9',
}

# Starting coordinates from the APS CWNeutron exercise. Fixed trial occupancies
# and fixed displacement parameters, deliberately not a structural refinement.
CIF = """data_trial
_cell_length_a 12.19
_cell_length_b 12.19
_cell_length_c 12.19
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_space_group_name_H-M_alt 'I a -3 d'
_space_group_IT_number 230
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
_atom_site_U_iso_or_equiv
Y1 Y 0.125 0 0.25 1 0.005
Fe1 Fe 0 0 0 0.5 0.005
Al1 Al 0 0 0 0.5 0.005
Al2 Al 0.375 0 0.25 0.5 0.005
Fe2 Fe 0.375 0 0.25 0.5 0.005
O1 O -0.03 0.05 0.15 1 0.005
"""


def require(ok, what):
    if not ok:
        raise ValueError(what)


def external():
    from GSASII import GSASIIscriptable as g2
    for name, extension, hint in [('native', 'raw', 'GSAS powder data'), ('exchange', 'xye', 'Topas')]:
        gpx = g2.G2Project(newgpx=name + '.gpx')
        h = gpx.add_powder_histogram('garnet.' + extension, 'inst_d1a.prm', fmthint=hint)
        with open(name + '.csv', 'w', newline='', encoding='ascii') as f:
            csv.writer(f).writerows(zip(*(h.getdata(k) for k in ('X', 'Yobs', 'Yweight')), strict=True))
    phase = gpx.add_phase('trial.cif', phasename='garnet', histograms=[h])
    gpx.set_Controls('cycles', 3)
    h.set_refinements({'Background': {'no. coeffs': 3, 'refine': True}})
    gpx.refine()
    phase = gpx.phase(0)
    phase.set_refinements({'Cell': True})
    gpx.refine()
    h = gpx.histogram(0)
    h.Export('powder', '.csv', 'histogram CSV file')
    h.Export('hkl', '.csv', 'reflection list CSV file')
    fit = dict(a=float(gpx.phase(0).get_cell()['length_a']), wR=float(h.get_wR()))
    Path('fit.json').write_text(json.dumps(fit, allow_nan=False), encoding='ascii')


def compare(folder, db, p, a, opt, raw):
    from server import routes_desktop as routes
    from workbench import publication
    original = db.asset(p, a)
    require(original['content'] == raw and sha256(raw).hexdigest()==SOURCE['garnet.raw'], 'raw bytes')
    # Independent extraction for this specific file, ignoring only final (0, 0).
    pairs = list(struct.iter_unpack('2s6s', b''.join(raw.splitlines()[2:])))
    require(len(pairs) == 2680 and tuple(map(int,pairs[-1])) == (0,0), 'D1A record length')
    ns, ys = zip(*[tuple(map(int, pair)) for pair in pairs[:-1]], strict=True)
    require(set(ns) == set(range(1,11)) and len(ys) == 2679 and ys[-1] == 135, 'counts')
    result = {}
    for name in ('native','exchange'):
        grid = list(csv.reader((folder/(name+'.csv')).read_text('ascii').splitlines()))
        result[name] = len(grid)
        accepted = (2679,) if name == 'exchange' else (2678,2679)
        require(len(grid) in accepted, name+' count')
        for i, row in enumerate(grid):
            x, y, w = map(float, row)
            require(abs(x-(2400+5*i)/100) < 1e-10 and y == ys[i] and abs(w*y-ns[i])<1e-12,
                    f'{name} point {i}')
    for key, filename in [('table','powder.csv'), ('reflections','hkl.csv')]:
        opt[key] = db.import_file(p, filename, 'table', (folder/filename).read_bytes())['id']
    preview = routes.gsas_exchange(dict(project=p, asset=a, action='preview', options=opt))
    require(preview['plot'] and preview['params']['instrument']['Type']=='PNC', 'neutron preview')
    rec = db.calculate(p, a, 'gsas_profile', preview['params'])
    require(rec['data'] == db.result(p, rec['id'])['data'], 'archive')
    require(rec['data'] == db.calculate(p, a, 'gsas_profile', rec['params'])['data'], 'rerun')
    fit = json.loads((folder/'fit.json').read_text('ascii'))
    require(12 < fit['a'] < 12.4, 'trial cell size')
    errors = []
    for row in rec['data']['gsas_reflections']:
        indices = [row[key] for key in 'hkl']
        d = fit['a']/math.sqrt(sum(v*v for v in indices))
        angle = 2*math.degrees(math.asin(1.909/(2*d)))
        errors.append(abs(angle-row['two_theta_deg']))
        require(row['phase_name']=='garnet' and sum(indices)%2==0 and abs(d-row['d_A'])<5.1e-6,
                'cell spacing, phase or centering')
    require(len(errors)>=30 and max(errors)<.00001, 'reflections')
    ss = weighted = total = 0.
    for i, (row, y) in enumerate(zip(rec['data']['gsas_profile'], ys, strict=True)):
        angle, obs, w, calc, bg, q, residual = row
        expected = (2400+5*i)/100
        require(angle==expected and obs==y and w==float(format(ns[i]/y,'.6g')), f'profile {i}')
        require(abs(q-4*math.pi*math.sin(math.radians(expected/2))/1.909)<5.01e-6, f'Q {i}')
        require(residual == y-calc and math.isfinite(bg), f'residual {i}')
        ss += residual**2
        weighted += ns[i]*residual**2/y
        total += ns[i]*y
    rms = math.sqrt(ss/len(ys))
    require(math.isclose(rms, rec['data']['metrics']['正权重点 RMSE'], rel_tol=1e-12), 'RMSE')
    wr = 100 * math.sqrt(weighted/total)
    require(math.isclose(wr, rec['data']['metrics']['STD 逐点 Rwp (%)'], rel_tol=1e-12), 'Rwp')
    require(abs(fit['wR'] - wr) < .0001, 'GSAS-II vs recomputed wR')
    output = routes.project_csv(dict(id=[p],result=[rec['id']]))
    with ZipFile(BytesIO(publication.build(rec,'D1A',{}))) as z:
        require(Path(output['path']).read_bytes()==z.read('gsas-profile.csv'), 'different CSV outputs')
        profile = list(csv.DictReader(z.read('gsas-profile.csv').decode('utf-8-sig').splitlines()))
        for row, n, y in zip(profile, ns, ys, strict=True):
            require(int(row['std_contributions'])==n and float(row['std_sigma'])==math.sqrt(y/n),
                    'original contribution count or sigma')
        for filename, n in [('gsas-profile.csv',2679), ('gsas-reflections.csv',len(errors))]:
            require(len(z.read(filename).splitlines())==n+1, 'publication '+filename)
    result.update(fit, n_hkl=len(errors), max_angle_deg=max(errors), rmse=rms,
                  recomputed_wR=wr)
    result['sha256'] = {f:sha256((folder/f).read_bytes()).hexdigest()
                        for f in (*SOURCE,'trial.cif','garnet.xye','powder.csv','hkl.csv')}
    return result


def run(args):
    require(ROOT == Path.cwd() and (args.gsas_root/'GSASII/GSASIIscriptable.py').is_file(),
            'Check desktop and GSAS-II source directories')
    sys.path.insert(0, str(ROOT))
    with TemporaryDirectory(dir=HERE) as tmp:
        folder = Path(tmp)
        os.environ.update(CRYSTAL_DATA_ROOT=tmp, CRYSTAL_PROJECT_DB=str(folder/'test.sqlite'))
        from server import routes_desktop as routes
        from workbench.store import Projects
        for name, digest in SOURCE.items():
            payload = (args.data/name).read_bytes()
            require(sha256(payload).hexdigest()==digest, 'Unrecognized input '+name)
            (folder/name).write_bytes(payload)
        (folder/'trial.cif').write_bytes(CIF.encode('ascii'))
        db = Projects(folder/'test.sqlite')
        p = db.create('D1A')['id']
        with patch.object(routes, 'store', return_value=db), patch.object(routes.settings, 'data_root', return_value=tmp):
            raw = folder/'garnet.raw'
            add = routes.project_add(dict(project=p, kind='xrd', paths=[str(raw)],
                conditions=dict(instrument='ILL D1A', wavelength_angstrom=1.909, intensity_unit='counts')))
            require(not add['errors'], str(add['errors']))
            a = add['added'][0]['id']
            opt = dict(wavelength=1.909, confirmed=True, channel=0)
            out = routes.gsas_exchange(dict(project=p, asset=a, action='export', options=dict(opt,weights='gsas_std')))
            require(out['points']==2679, 'point count')
            (folder/'garnet.xye').write_bytes(Path(out['path']).read_bytes())
            system = Path(os.environ['SystemRoot'])
            env = {k:str(v) for k,v in dict(SystemRoot=system, WINDIR=system, PATH=system/'System32',
                  HOME=folder, USERPROFILE=folder, LOCALAPPDATA=folder, APPDATA=folder, TEMP=folder, TMP=folder,
                  MPLBACKEND='Agg', MPLCONFIGDIR=folder/'mpl', OPENBLAS_NUM_THREADS=1).items()}
            subprocess.run([str(args.python.resolve(strict=True)), '-B', '-I', str(Path(__file__).resolve()),
                            '--external', str(args.gsas_root.resolve())], cwd=folder, env=env, check=True, timeout=180)
            report = compare(folder, db, p, a, opt, raw.read_bytes())
            if args.flutter:
                from verify_gsas_wire import dialog
                before = {r['id'] for r in db.overview(p)['results']}
                dialog(str(args.flutter.resolve(strict=True)), ROOT, p, a)
                key, = {r['id'] for r in db.overview(p)['results']} - before
                saved = db.result(p, key)
                require(saved['params']['instrument']['Type']=='PNC', 'dialog radiation')
                require(abs(saved['data']['metrics']['STD 逐点 Rwp (%)']-report['recomputed_wR'])<1e-9,
                        'dialog Rwp')
                report['flutter_sqlite'] = True
            print(json.dumps(report, allow_nan=False))


if __name__ == '__main__':
    if sys.argv[1:2] == ['--external']:
        sys.path.insert(0, sys.argv[2])
        external()
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        for key in ('--python','--gsas-root','--data'):
            parser.add_argument(key, type=Path, required=True)
        parser.add_argument('--flutter', type=Path)
        run(parser.parse_args())
