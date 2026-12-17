"""One offline smoke test using a temporary Edge profile and synthetic UI events.

Run directly from desktop with python -B tests/verify_crystalwalk_offline.py.
No project service, developer profile or external URL is needed.
"""
from pathlib import Path
from html import unescape
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets' / 'crystalwalk'
EDGE = Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')

PROBE = """
 var rec=[];
 function log(s){if(rec.length<24)rec.push(s);document.documentElement.dataset.cwerrors=JSON.stringify(rec);}
 window.addEventListener('error',function(e){log('error '+(e.message||e.target.src||e.target.href||'unknown'));},true);
 window.addEventListener('securitypolicyviolation',function(e){log('policy '+e.violatedDirective+' '+e.blockedURI);});
 window.setInterval(function(){
    const root=document.documentElement;
    if(root.dataset.crystalWalkReady==='1'&&!root.dataset.cwClicked){
       root.dataset.cwClicked='1';
       document.getElementById('selected_lattice').click();
       window.setTimeout(()=>document.getElementById('cubic_primitive').click(),500);
    }
    root.dataset.cwChoice=document.getElementById('selected_lattice').textContent.trim();
    root.dataset.cwcanvas=document.querySelectorAll('canvas').length;
    root.dataset.cwExternal=performance.getEntriesByType('resource').filter(e=>/^(https?|wss?|ftp):/i.test(e.name)).length;
    root.dataset.cwRequires=typeof require==='function'?Object.keys(require.s.contexts._.defined).length:'0';
 },250);
"""


def verify():
    if not EDGE.is_file():
        raise RuntimeError("Edge missing. This check requires a local WebGL-capable Edge installation.")
    with tempfile.TemporaryDirectory(dir=ROOT / 'tests', prefix='cw离线-') as tmp:
        temp = Path(tmp)
        root = temp / 'viewer'
        shutil.copytree(ASSETS, root)
        page = root / 'index.html'
        html = page.read_text(encoding='utf8')
        for element in ('openJSON', 'exportJSON', 'snapshotTT', 'stlTT'):
            if f'id="{element}"' not in html:
                raise AssertionError('Missing local action ' + element)
        for element in ('saveOnlinett', 'downloadProject', 'searchField', 'qr_png'):
            if f'id="{element}"' in html:
                raise AssertionError('Unexpected network action ' + element)
        scripts = [root / 'scripts' / name for name in
                   ('main.js', 'storeProject.js', 'menu_modules/libraryTab.js', 'config.js')]
        content = html + ''.join(path.read_text(encoding='utf8') for path in scripts)
        if re.search(r'google-analytics|herokuapp|https?://|\$\.ajax\(', content, re.I):
            raise AssertionError('Unexpected remote dependency')
        page.write_text(html.replace('<script data-main=', '<script src="local-probe.js"></script><script data-main='), encoding='utf8')
        (root / 'local-probe.js').write_text(PROBE, encoding='utf8')
        args = [
            str(EDGE), '--headless=new', '--user-data-dir=' + str(temp / 'profile'),
            '--no-first-run', '--no-default-browser-check', '--disable-extensions',
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--disable-features=MediaRouter,OptimizationHints,EdgeWallet,EdgeShoppingAssistant',
            '--host-resolver-rules=MAP * ~NOTFOUND', '--proxy-server=http://127.0.0.1:9',
            '--window-size=1440,960', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
            '--virtual-time-budget=5500', '--dump-dom', page.as_uri()
        ]
        proc = subprocess.run(args, capture_output=True, timeout=50, check=True, cwd=temp,
                              creationflags=subprocess.CREATE_NO_WINDOW)
        dom = proc.stdout.decode('utf8', 'replace')
        tag = next((line for line in dom.splitlines() if '<html ' in line), '')
        attrs = dict(re.findall(r'data-([a-z-]+)="([^"]*)"', tag))
        if (attrs.get('crystal-walk-ready') != '1' or attrs.get('cw-choice') != 'Cubic Simple'
                or int(attrs.get('cwcanvas', '0')) < 1 or attrs.get('cw-external') != '0'
                or attrs.get('cwerrors') or b'Content Security Policy' in proc.stderr):
            raise AssertionError(unescape(tag[:500]))
        print('PASS CrystalWalk offline, Cubic Simple, canvases', attrs['cwcanvas'],
              'modules', attrs['cw-requires'], 'external resources', attrs['cw-external'])


if __name__ == '__main__':
    verify()
