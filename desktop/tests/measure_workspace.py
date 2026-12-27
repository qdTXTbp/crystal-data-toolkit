"""Exercise the complete Release HomePage with a verified candidate's frozen server."""
import argparse
import datetime
import json
import math
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import uuid

from measure_windows_interaction import ROOT, UI, synthetic
from private_windows import _private_child
import verify_candidate as candidate
from smoke_frozen import service

DRIVER = ('windows_performance.dart', 'workspace_performance.dart', 'workspace_rotation.dart')
MODE = 'release-workspace-private'


def positive(x):
    return type(x) in (int, float) and math.isfinite(x) and x > 0


def verify(report, hashes):
    if report.get('mode') != MODE or len(hashes) != 5 or len(set(hashes)) != 5:
        raise ValueError('Invalid workspace mode or duplicate inputs')
    if not all(positive(report.get(key)) for key in (
            'physical_width', 'physical_height', 'device_pixel_ratio', 'flutter_peak_rss_bytes')):
        raise ValueError('Missing window metrics')
    prev = 0
    trials = report['spectrum_trials']
    for row, digest in zip(trials, hashes, strict=True):
        times = [row.get(key) for key in ('checked_ms','imported_ms','overview_ms','interactive_ms')]
        if (row.get('sha256') != digest or type(row.get('points')) is not int or row['points'] != 1000000
                or type(row.get('channels')) is not int or row['channels'] != 2
                or row.get('probe_x') != 500000 or row.get('probe_y') != 11
                or type(row.get('frame')) is not int or row['frame'] <= prev
                or type(row.get('scroll_required')) is not bool
                or not all(map(positive, times)) or not times[0] <= times[1] <= times[2] <= times[3] <= 60000):
            raise ValueError('Invalid spectrum trial')
        prev = row['frame']
    median = statistics.median(row['interactive_ms'] for row in trials)
    if median != report['median_ms'] or report['meets_3s'] is not (median <= 3000):
        raise ValueError('Inconsistent latency')
    for key, scope, bonds in (('crystal_sync','ProjectsDialog/CrystalSync',0),
                              ('ball_stick','HomePage/Struct3View',2700)):
        row = report[key]
        counts = [row[k] for k in ('rasterized_frames','camera_frames','animation_callbacks','pointer_moves')]
        if (row.get('scope') != scope or row.get('input') != 'synthetic-cif-pointer-drag'
                or row['atoms'] != 1000 or row['bonds'] != bonds
                or any(type(c) is not int for c in counts) or not 2 <= counts[0] <= counts[1] == counts[2] <= counts[3]
                or type(row['elapsed_us']) is not int or row['elapsed_us'] < 12000000
                or row['fps'] != counts[0] * 1e6 / row['elapsed_us']
                or row['meets_30fps'] is not (row['fps'] >= 30)):
            raise ValueError(f'Invalid pointer/frame measurement: {key}, bonds={row.get("bonds")}, counts={counts}')
    return report


def specimen(path):
    header = """data_perf
_cell_length_a 20
_cell_length_b 20
_cell_length_c 20
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_space_group_name_H-M_alt 'P 1'
_space_group_IT_number 1
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
"""
    with path.open('x',encoding='ascii',newline='\n') as stream:
        stream.write(header)
        for i in range(1000):
            # Default anion-pair rendering excludes Si-Si. Alternate species
            # on the lattice so only the 3 * 9 * 10 * 10 internal edges draw.
            symbol = ('Si', 'O')[(i%10 + i//10%10 + i//100) % 2]
            stream.write(f'{symbol}{i+1} {symbol} 0.{i%10} 0.{i//10%10} 0.{i//100} 1\n')


def probe_assets(ui):
    """Use the release allowlist only for manifests that declare the offline fonts."""
    assets = ['assets/logo.png']
    # The historical v5.1.0 comparison uses its original pubspec and logo alone.
    if 'assets/fonts/' in (ui/'pubspec.yaml').read_text(encoding='utf-8-sig'):
        package = candidate.build_windows
        assets.extend('assets/fonts/'+name for name in (*package.SC_ASSETS, package.ICON_FONT))
    return assets


def build(folder, flutter, *, clipboard=False):
    # Use a separate project so a probe can never become the production executable.
    ui = folder/'probe'
    drivers = ('native_clipboard.dart',) if clipboard else DRIVER
    entry = drivers[0] if clipboard else 'workspace_performance.dart'
    files = [*sorted(UI.glob('lib/**/*.dart')), *sorted((UI/'windows/runner').rglob('*')),
             *(UI/'test'/n for n in drivers),
             *(UI/n for n in (*probe_assets(UI),'pubspec.yaml','pubspec.lock',
                              'windows/CMakeLists.txt','windows/flutter/CMakeLists.txt'))]
    hashes = {}
    for file in files:
        if file.is_dir():
            continue
        relative = file.relative_to(UI)
        target = ui/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(file,target)
        hashes[relative.as_posix()] = candidate.sha256(target)
    env = dict(os.environ, FLUTTER_SUPPRESS_ANALYTICS='true', DART_SUPPRESS_ANALYTICS='true', CI='true')
    if env.get('CRYSTAL_OFFLINE_BUILD') == '1':
        # Use a dedicated build directory. Only seed the two verified plugin
        # SDKs. The production runner and previous probes are never copied.
        from zipfile import ZipFile
        tools = candidate.build_windows
        tools.preflight_offline(flutter)
        for name in tools.OFFLINE_SDK:
            package = UI/'build/windows/x64/packages'/name/(name+'.nupkg')
            target = ui/'build/windows/x64/packages'/name
            target.mkdir(parents=True)
            local = target/package.name
            shutil.copyfile(package, local)
            if candidate.sha256(local) != tools.OFFLINE_SDK[name]:
                raise ValueError('Offline SDK changed during staging')
            with ZipFile(local) as sdk:
                sdk.extractall(target)
    if 'url: "https://pub.flutter-io.cn"' in (ui/'pubspec.lock').read_text(encoding='utf8'):
        # With --offline this selects the existing mirror-specific cache.
        env['PUB_HOSTED_URL'] = 'https://pub.flutter-io.cn'
    for args in (['pub','get','--offline','--enforce-lockfile'],
                 ['build','windows','--release','--no-pub',f'--target=test/{entry}']):
        subprocess.run([str(flutter),'--no-version-check',*args],cwd=ui,env=env,check=True,timeout=900)
    program, = (ui/'build/windows').glob('*/runner/Release/crystal_ui.exe')
    return program, hashes


def run(folder, program, frozen):
    raw = synthetic(folder)
    cif = folder/'test.cif'
    specimen(cif)
    cif_sha = candidate.sha256(cif)
    data = folder/'资料'
    data.mkdir()
    prefs = folder/'CrystalDataToolkit'/'welcome.json'
    prefs.parent.mkdir()
    prefs.write_text('{"language":"zh","completed":true}',encoding='utf8')
    system = Path(os.environ['SystemRoot'])
    env = dict(SystemRoot=system,WINDIR=system,PATH=system/'System32',
               CRYSTAL_DATA_ROOT=data,MPLBACKEND='Agg',MPLCONFIGDIR=folder/'mpl',
               USERPROFILE=folder,APPDATA=folder,LOCALAPPDATA=folder,TMP=folder,TEMP=folder,
               PYINSTALLER_RESET_ENVIRONMENT='1')
    env = {k:str(v) for k,v in env.items()}
    report = folder/'measure.json'
    with service(frozen,env,local_client=True) as (read,port,token):
        health = read('health')
        if not health['frozen'] or Path(health['data_root']) != data or read('desktop/projects')['projects']:
            raise ValueError('Expected empty temporary workspace')
        items = [dict(project=read('desktop/project/create',{'name':path.stem})['id'],
                      file=str(path),sha256=digest) for path,digest in raw.items()]
        client = dict(env,CRYSTAL_PERF_PORT=port,CRYSTAL_PERF_TOKEN=token,CRYSTAL_PERF_CIF=cif,
                      CRYSTAL_PERF_INPUTS=json.dumps(items),CRYSTAL_PERF_OUTPUT=report)
        status = _private_child('Perf-'+uuid.uuid4().hex,program.parent,client,[str(program)])
        if status!=0:
            failure = folder/'measure.json.failure'
            if failure.exists():
                raise RuntimeError(failure.read_text(encoding='utf8')[:700].replace(token,'[redacted]'))
            raise RuntimeError('Release probe exit '+str(status))
        for item in items:
            entry = read('desktop/project?id='+item['project'])
            asset, = entry['assets']
            if (entry['results'] or asset['metadata']['points']!=1000000
                    or item['sha256']!=asset['sha256'] or candidate.sha256(Path(item['file']))!=asset['sha256']):
                raise ValueError('Modified or incomplete synthetic spectrum')
        extra, = [p for p in read('desktop/projects')['projects'] if p['id'] not in {i['project'] for i in items}]
        asset, = read('desktop/project?id='+extra['id'])['assets']
        if asset['sha256']!=cif_sha or candidate.sha256(cif)!=cif_sha:
            raise ValueError('Invalid crystal input')
    result = verify(json.loads(report.read_text(encoding='utf8')),list(raw.values()))
    result.update(cif_sha256=cif_sha,inputs_sha256=list(raw.values()))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate',type=Path)
    parser.add_argument('--flutter',type=Path,default=Path(r'F:\toolchains\flutter\bin\flutter.bat'))
    args = parser.parse_args()
    if sys.platform!='win32':
        raise RuntimeError('Windows only')
    release = candidate.candidate_folder(args.candidate)
    portable,_ = candidate.verify_manifest(release)
    app = release/candidate.APP
    candidate.plain(app,directory=True)
    expected = candidate.build_windows.version(UI/'pubspec.yaml')
    files = candidate.build_windows.payload_files(app,expected)
    with tempfile.TemporaryDirectory(prefix='perf_',dir=ROOT/'tests') as temp:
        folder = Path(temp)
        program,hashes = build(folder,args.flutter.resolve(strict=True))
        candidate.extract_checked(portable,app,files,folder/'dist')
        engine = folder/'dist'/'CrystalServer'/'CrystalServer.exe'
        result = run(folder,program,engine)
        result.update(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                      windows=platform.version(),cpu=platform.processor(),
                      source_sha256=hashes,candidate=release.name,
                      portable_sha256=candidate.sha256(portable),
                      engine_sha256=candidate.sha256(engine),
                      probe_aot_sha256=candidate.sha256(program.parent/'data/app.so'))
        output = ROOT/'tests'/('workspace-performance-'+uuid.uuid4().hex+'.json')
        with output.open('x',encoding='utf8') as stream:
            json.dump(result,stream,indent=2,ensure_ascii=False,allow_nan=False)
        print(output)
        print('ms',result['median_ms'],'FPS',result['crystal_sync']['fps'],result['ball_stick']['fps'])
        if not (result['meets_3s'] and result['crystal_sync']['meets_30fps'] and result['ball_stick']['meets_30fps']):
            raise SystemExit(1)


if __name__=='__main__':
    main()
