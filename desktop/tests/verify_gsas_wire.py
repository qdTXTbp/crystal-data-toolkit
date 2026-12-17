"""Run the real GSAS-II dialog with a temporary project and official CSV fixtures."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory


def dialog(flutter, root, project, asset):
    from server.app import serve
    token = secrets.token_hex(24)
    server, port = serve(token=token)
    try:
        env = dict(os.environ, XRD_WIRE_TOKEN=token, XRD_WIRE_PORT=str(port),
                   XRD_WIRE_PROJECT=project, XRD_WIRE_ASSET=asset)
        subprocess.run([flutter,'test','--no-pub','--reporter','expanded','test/gsas_wire.dart'],
                       cwd=root/'flutter_ui', env=env, check=True, timeout=150)
    finally:
        server.shutdown()
        server.server_close()


def verify(flutter):
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    with TemporaryDirectory(dir=root/'tests') as temp:
        dbfile = Path(temp)/'test.sqlite'
        os.environ.update(CRYSTAL_DATA_ROOT=temp, CRYSTAL_PROJECT_DB=str(dbfile))
        from test_gsas_reference import fixture, validate
        from workbench.store import Projects
        db = Projects(dbfile)
        folder = Path(temp)/'excluded'
        project, asset, _ = fixture(folder, db, 'excluded', .036, True)
        for name in ('powder.csv', 'hkl.csv'):
            db.import_file(project, name, 'table', (folder/name).read_bytes())
        dialog(flutter, root, project, asset)
        stored = Projects(dbfile)
        entry, = stored.overview(project)['results']
        rec = stored.result(project, entry['id'])
        assert rec['params']['excluded_ranges'] == [[30,32]]
        assert stored.asset(project, asset)['content'] == (folder/'raw.csv').read_bytes()
        print('PASS Flutter and SQLite', validate(rec, folder, .036, True))


if __name__=='__main__':
    verify(sys.argv[1])
