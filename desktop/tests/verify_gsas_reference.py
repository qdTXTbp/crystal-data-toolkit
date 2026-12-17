"""Optional GSAS-II integration test. No GPX file or code is accepted by the application.

Run from desktop with --python PATH and --gsas-root PATH (contains GSASII/).
Use only a trusted GSAS-II installation. Only synthetic inputs leave the test service.
"""
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CASES = (("counts", 0.0, False), ("sigma", .036, True), ("excluded", .036, True))


def generate(folder, zero):
    wave=1.5406
    folder.mkdir()
    inst = '#GSAS-II instrument parameter file for synthetic CW test\nType:PXC;Bank:1\n'+f'Lam:{wave};Zero:{zero};Polariz.:0.7;Azimuth:0.0\n'+'U:2.0;V:-2.0;W:5.0;X:0.5;Y:0.4;Z:0.0;SH/L:0.002\n'
    (folder/'synthetic.instprm').write_text(inst,encoding='ascii',newline='\n')
    peaks=[]
    for symbol,a in (('Al',4.0495),('Ni',3.5238)):
        (folder/(symbol+'.cif')).write_text(f"""data_{symbol}
_cell_length_a {a}
_cell_length_b {a}
_cell_length_c {a}
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_space_group_name_H-M_alt 'F m -3 m'
_space_group_IT_number 225
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
_atom_site_U_iso_or_equiv
{symbol}1 {symbol} 0 0 0 1 0.005
""",encoding='ascii',newline='\n')
        for msq in [3,4,8,11,12,16,19,20]:
            arg=wave*math.sqrt(msq)/(2*a)
            if arg<1:
                peaks.append((2*math.degrees(math.asin(arg))+zero,4000/msq))
    with (folder/'raw.csv').open('x',encoding='ascii',newline='\n') as f:
        f.write('2theta,counts,sigma\n')
        for i in range(2201):
            x=10+i*.05
            y=round(90+sum(b*math.exp(-((x-p)/.06)**2) for p,b in peaks))
            if i==10:y=0
            f.write(f'{x:.2f},{y},{2+i%5}\n')


def reference(folder):
    from GSASII import GSASIIscriptable as g2
    project = g2.G2Project(newgpx=str(folder/'synthetic.gpx'))
    hist = project.add_powder_histogram(str(folder/'data.xye'),
                                        str(folder/'synthetic.instprm'), fmthint='Topas')
    for symbol in ('Ni', 'Al'):
        project.add_phase(str(folder/(symbol+'.cif')), phasename=symbol, histograms=[hist])
    if folder.name == 'excluded':
        hist.Excluded([[30., 32.]])
    project.set_Controls('cycles', 2 if folder.name == 'excluded' else 0)
    project.refine()
    hist = project.histogram(0)
    hist.Export(str(folder/'powder'), '.csv', 'histogram CSV file')
    hist.Export(str(folder/'hkl'), '.csv', 'reflection list CSV file')


def exchange(db, folder, sigma):
    from workbench.gsas_exchange import export_xye
    project = db.create('synthetic')['id']
    asset = db.import_file(project, 'raw.csv', 'xrd', (folder/'raw.csv').read_bytes())['id']
    options = dict(channel=0, confirmed=True, wavelength=1.5406)
    xye, n = export_xye(db.asset(project, asset), dict(options, weights='sigma' if sigma else 'counts',
                                                        sigma_channel=1))
    if n != 2201:
        raise ValueError("Unexpected point count")
    (folder/'data.xye').write_bytes(xye)
    return project, asset, options


def read_result(db, folder, project, asset, options):
    for key, file in [('table', 'powder.csv'), ('reflections', 'hkl.csv')]:
        options[key] = db.import_file(project, file, 'table', (folder/file).read_bytes())['id']
    if folder.name == 'excluded':
        options['excluded_ranges'] = [[30, 32]]
    return db.calculate(project, asset, 'gsas_profile', options)


def hashes(folder):
    names = ['raw.csv', 'Al.cif', 'Ni.cif', 'synthetic.instprm', 'data.xye', 'powder.csv', 'hkl.csv']
    return {name: sha256((folder/name).read_bytes()).hexdigest() for name in names}


def run(args):
    if ROOT != Path.cwd() or not (args.gsas_root/'GSASII/GSASIIscriptable.py').is_file():
        raise ValueError('Check desktop and GSAS-II source directories')
    sys.path.insert(0, str(ROOT))
    from workbench.store import Projects
    from test_gsas_reference import validate
    with tempfile.TemporaryDirectory(dir=HERE, prefix='gsas_') as tmp:
        base = Path(tmp)
        system = Path(os.environ['SystemRoot'])
        env = {k:str(v) for k,v in dict(SystemRoot=system, WINDIR=system, PATH=system/'System32',
              HOME=base, USERPROFILE=base, LOCALAPPDATA=base, APPDATA=base, TEMP=base, TMP=base,
              MPLBACKEND='Agg', MPLCONFIGDIR=base/'mpl', OPENBLAS_NUM_THREADS=1).items()}
        db = Projects(base/'scratch.sqlite')
        for name, zero, sigma in CASES:
            folder = base/name
            generate(folder, zero)
            inputs = exchange(db, folder, sigma)
            before = sha256((folder/'data.xye').read_bytes()).hexdigest()
            subprocess.run([str(args.python.resolve(strict=True)), '-B', '-I', str(Path(__file__).resolve()),
                            '--external', str(args.gsas_root.resolve()), str(folder)],
                           cwd=folder, env=env, check=True, timeout=180)
            if before != hashes(folder)['data.xye']:
                raise ValueError('GSAS-II changed input XYE')
            result = read_result(db, folder, *inputs)
            checked = validate(result, folder, zero, sigma)
            print(json.dumps(dict(case=name, sha256=hashes(folder), checks=checked), ensure_ascii=True))


if __name__ == '__main__':
    if sys.argv[1:2] == ['--external']:
        sys.path.insert(0, sys.argv[2])
        reference(Path(sys.argv[3]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('--python', type=Path, required=True)
        parser.add_argument('--gsas-root', type=Path, required=True)
        run(parser.parse_args())
