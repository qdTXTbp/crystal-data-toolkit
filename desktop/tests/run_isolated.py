"""Isolated desktop tests. No arguments only prints the test inventory.

Use --run test_slab test_bvs for targeted checks or --suite all for non-GUI
coverage. --suite compatibility runs historical Tk tests on private Win32 desktops.
Never discover/import legacy GUI scripts into the runner process.
"""
import argparse
import ast
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / 'tests'
BUILD = ROOT / 'flutter_ui' / 'build'


def inventory():
    tests = {}
    for path in sorted(TESTS.glob('test_*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
        # A shared fixture may inherit TestCase in a different module. Running
        # such a file as a script can exit 0 without executing a single test.
        unit = any(isinstance(c, ast.ClassDef) and (
            any(ast.unparse(b).split('.')[-1] == 'TestCase' for b in c.bases)
            or any(isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and
                   f.name.startswith('test_') for f in c.body))
            for c in tree.body)
        tests[path.stem] = 'unit' if unit else 'script'
    return tests


def legacy_window(name):
    source = (TESTS / (name + '.py')).read_text(encoding='utf-8-sig')
    tree = ast.parse(source)
    return any(isinstance(node, ast.Call) and
               ast.unparse(node.func).split('.')[-1] in {'_run_gui', 'Tk', 'Toplevel', 'mainloop'}
               for node in ast.walk(tree))


def stage(dest):
    trees = ('assets', 'core', 'docs', 'server', 'workbench', 'vendor', 'webui',
             'packaging', 'third-party', '示例数据', 'flutter_ui/lib', 'flutter_ui/test',
             'flutter_ui/windows/runner',
             'tests/crystal_refs', 'tests/cordierite_refs', 'tests/cie_reference', 'tests/nist_gauss', 'tests/gem_reference', 'tests/gsas_reference',
             'tests/fixtures523', 'tests/paper_paths522', 'tests/paper_paths523', 'tests/reference_paths523')
    files = set()
    for pattern in ('*.py', '*.ps1', '*.txt', 'LICENSE', 'tests/*.py', 'tests/*.json',
                    'tests/*.csv', 'flutter_ui/assets/logo.png', 'flutter_ui/assets/fonts/*', 'flutter_ui/pubspec.yaml',
                    'flutter_ui/tool/command_catalog.dart',
                    'flutter_ui/windows/CMakeLists.txt',
                    'flutter_ui/windows/flutter/CMakeLists.txt'):
        files.update(ROOT.glob(pattern))
    for tree in trees:
        files.update((ROOT / tree).rglob('*'))
    for tree in (ROOT / '.extension-runtime').glob('wasmtime*'):
        files.update(tree.rglob('*'))
    hashes = {}
    for source in sorted(files):
        rel = source.relative_to(ROOT)
        if not source.is_file() or '__pycache__' in rel.parts or source.suffix == '.pyc':
            continue
        if (not source.resolve().is_relative_to(ROOT) or source.name.startswith('.env')
                or source.suffix.lower() in ('.key', '.ini', '.pfx', '.sqlite3', '.db', '.pem')):
            raise ValueError(f'Unexpected file in test sources: {rel}')
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        hashes[rel.as_posix()] = hashlib.sha256(target.read_bytes()).hexdigest()
    # Three test modules use the shared repository-level examples via parents[2].
    examples = dest.parent / 'examples'
    examples.mkdir()
    for name in ('raman-demo.csv', 'silicon-demo.cif'):
        source = ROOT.parent / 'examples' / name
        if not source.resolve().is_relative_to(ROOT.parent):
            raise ValueError('Unexpected example path')
        target = examples / name
        shutil.copyfile(source, target)
        hashes['../examples/' + name] = hashlib.sha256(target.read_bytes()).hexdigest()
    return hashes


def fixtures(dest, env):
    """Public data only for structures. Spectra are NOT reference measurements."""
    data = dest / '工具数据'
    crystals = data / '晶体结构'
    library = data / '参考谱库'
    packs = data / 'RRUFF数据包'
    for folder in (crystals, library, packs):
        folder.mkdir(parents=True)
    for path in (dest / 'tests' / 'cordierite_refs').glob('*.cif'):
        shutil.copyfile(path, crystals / path.name)
    with zipfile.ZipFile(packs / 'unrated_unoriented.zip', 'x', zipfile.ZIP_DEFLATED) as pack:
        for i in range(12):
            name = 'Synthetic_' + ('Zircon' if i == 11 else f'{i:02}')
            centers = (160 + 24*i, 480 + 31*i, 880 + 27*i, 1220 + 19*i)
            # The manual-marker test needs a visible signal 25 units from a peak.
            widths = (4, 4, 38 if i == 0 else 4, 4)
            def y(x):
                return sum(h * math.exp(-.5 * ((x-c) / width)**2)
                           for c, h, width in zip(centers, (83, 45, 100, 62), widths))
            rows = ''.join(f'{x},{y(x):.7f}\n' for x in range(100, 1501))
            (library / (name + '.csv')).write_text('Shift,Intensity\n' + rows, encoding='utf8')
            pack.writestr(name + '.txt', f'##NAMES={name}\n##RRUFFID=SYNTH{i}\n' + rows)
    subprocess.run([sys.executable, '-B', '-c',
                    "import jws2csv as t; assert len(t.rruff_peak_index('unrated_unoriented')) == 12"],
                   cwd=dest, env=env, check=True, timeout=60)


def environment(dest):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('CRYSTAL_')}
    tmp = dest / 'tmp'
    tmp.mkdir()
    env.update(PYTHONUNBUFFERED='1', TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp), PYTHONUTF8='1',
               PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1',
               PYTHONPATH=os.pathsep.join(map(str, (dest, dest / 'tests'))),
               MPLCONFIGDIR=str(tmp / 'mpl'))
    return env


def run_one(name, kind, dest, env, logs):
    # Scripts manage their own exit codes. Unittest modules must collect tests.
    args = ['-m', 'unittest', '-v', name] if kind == 'unit' else [f'tests/{name}.py']
    if name in ('test_server_api', 'test_server_api2'):
        # These tests start with a single spectrum for negative chart checks,
        # then load the rest for multi-curve operations.
        data = dest / '工具数据'
        paths = sorted(map(str, (data / '参考谱库').glob('Synthetic_*.csv')))
        assert len(paths) == 12
        (data / '会话.json').write_text(json.dumps(dict(files=paths[:1], active=paths[0])), encoding='utf8')
        env = dict(env, CRYSTAL_REGRESSION_SPECTRA=json.dumps(paths[1:9]))
    start = time.monotonic()
    log = logs / (name + '.log')
    if legacy_window(name):
        from private_windows import isolated
        code = isolated(name, dest, env, log)
    else:
        with log.open('xb') as stream:
            proc = subprocess.Popen([sys.executable, '-B', *args], cwd=dest, env=env,
                                    stdout=stream, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
            try:
                code = proc.wait(timeout=360)
            except subprocess.TimeoutExpired:
                if os.name == 'nt':
                    subprocess.run(['taskkill.exe', '/PID', str(proc.pid), '/T', '/F'],
                                   stdout=stream, stderr=subprocess.STDOUT)
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
                code = 'timeout'
    text = log.read_text(encoding='utf8', errors='replace')
    count = re.search(r'^Ran (\d+) tests? in ', text, flags=re.M)
    n = int(count[1]) if count else None
    skipped = re.search(r'\bskipped=(\d+)', text)
    notices = [line[:250] for line in text.splitlines()
               if not line.lstrip().startswith('[OK]') and re.search(r'(?:^|\s|\[|（|\()(?:SKIP\b|跳过|skipped\b)', line, re.I)]
    notices += [line[:250] for line in text.splitlines() if line.startswith(('Exception ignored', 'Traceback (most recent call last)'))]
    state = 'ok'
    if code or (kind == 'unit' and not n) or re.search(r'^\s*\[FAIL\]', text, flags=re.M):
        state = 'failed'
    elif notices or skipped:
        state = 'review'
    return dict(name=name, kind=kind, state=state, exit=code, tests=n,
                skipped=int(skipped[1]) if skipped else 0, notices=notices,
                seconds=round(time.monotonic()-start, 2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--with-gsas-lab', action='store_true',
                        help='Enable the real, local GSAS-II test in test_research_jobs523 only.')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--suite', choices=['unit', 'script', 'all', 'compatibility'])
    group.add_argument('--run', nargs='+')
    args = parser.parse_args()
    tests = inventory()
    if args.run:
        if set(args.run) - tests.keys() or len(set(args.run)) != len(args.run):
            parser.error('Specify distinct test_ module names in tests/')
        selected = args.run
    elif args.suite == 'compatibility':
        selected = [k for k in tests if legacy_window(k)]
    elif args.suite:
        selected = [k for k, v in tests.items() if args.suite in ('all', v)]
    else:
        print({k: list(tests.values()).count(k) for k in ('unit', 'script')})
        return 0
    excluded = [] if args.suite == "compatibility" or args.run else [n for n in selected if legacy_window(n)]
    if excluded:
        selected = [n for n in selected if n not in excluded]
        print(f'Excluded {len(excluded)} visible legacy Tk modules:', ', '.join(excluded), flush=True)
    if not selected:
        parser.error('No tests selected')
    BUILD.mkdir(parents=True, exist_ok=True)
    logs = BUILD / ('regression-' + uuid.uuid4().hex[:10])
    logs.mkdir()
    print(logs, flush=True)
    rows = []
    with tempfile.TemporaryDirectory(dir=logs, prefix='src-') as folder:
        dest = Path(folder)
        env = environment(dest)
        hashes = stage(dest)
        (logs / 'sources.json').write_text(json.dumps(hashes, sort_keys=True), encoding='utf8')
        fixtures(dest, env)
        for name in selected:
            settings = dest / '工具设置.ini'
            settings.unlink(missing_ok=True)
            case_env = env
            if args.with_gsas_lab and name == 'test_research_jobs523':
                case_env = dict(env, CRYSTAL_VERIFY_GSAS_LAB="1")
            row = run_one(name, tests[name], dest, case_env, logs)
            rows.append(row)
            print(len(rows), '/', len(selected), name, row['state'], flush=True)
            (logs / 'results.json').write_text(json.dumps(dict(python=sys.version, excluded_legacy_windows=excluded, rows=rows,
                remaining=selected[len(rows):]), indent=2, ensure_ascii=False), encoding='utf8')
    return int(any(row['state'] != 'ok' for row in rows))


if __name__ == '__main__':
    sys.exit(main())
