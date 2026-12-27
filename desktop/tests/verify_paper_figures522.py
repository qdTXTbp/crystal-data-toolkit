"""Read back actual files made with observe522_papers.py. Never generate a plot.

From desktop: python3.15.exe -B tests/verify_paper_figures522.py <stage>
Use --case NAME with an individual stage (including a separate tool window).
"""
import argparse
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import load_workbook
from PIL import Image
if __package__:
    from . import verify_crystal_papers522 as crystal
    from . import verify_grid_papers522 as grid
    from . import verify_spectral_papers522 as spectra
else:
    import verify_crystal_papers522 as crystal
    import verify_grid_papers522 as grid
    import verify_spectral_papers522 as spectra

CASES = set(crystal.CASES) | set(grid.CASES) | set(spectra.CASES) | {
    'peaks','fit','cie','panels','ternary','composition','pca_report'
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def same(a, b, eps=1e-8):
    return math.isclose(float(a), float(b), rel_tol=1e-10, abs_tol=eps)


def csv_rows(z, name):
    return list(csv.DictReader(StringIO(z.read(name).decode('utf-8-sig'), newline='')))


def read_excel(z, name):
    wb = load_workbook(BytesIO(z.read(name)), read_only=True, data_only=True)
    try:
        return list(wb.active.values)
    finally:
        wb.close()


def physical(svg, pdf, png, width, height=None, dpi=300):
    box = re.search(rb'/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)', pdf)
    require(box and pdf.startswith(b'%PDF-'), 'Missing PDF dimensions')
    mm = [float(x)*25.4/72 for x in box.groups()]
    require(abs(mm[0]-width) < .5 and (height is None or abs(mm[1]-height) < .5),
            'Unexpected PDF page size')
    details = {'pdf_mm': [round(v, 3) for v in mm]}
    if svg:
        page = ET.fromstring(svg)
        for i, dim in enumerate(('width','height')):
            value = page.attrib[dim]
            require(value.endswith(('mm','pt')), 'SVG uses unspecified units')
            length = float(value[:-2]) * (25.4/72 if value.endswith('pt') else 1)
            require(abs(length-mm[i]) < .5, 'SVG and PDF dimensions differ')
    if png:
        with Image.open(BytesIO(png)) as im:
            require(abs(im.width-width*dpi/25.4) <= 1 and
                    (height is None or abs(im.height-height*dpi/25.4) <= 1),
                    'Raster page size drift')
            ink = im.convert("L").point(lambda v: 255 if v < 244 else 0).getbbox()
            require(ink and min(ink[0], ink[1], im.width-ink[2], im.height-ink[3]) >= 1,
                    'Blank or clipped figure')
            details['pixels'] = list(im.size)
    return details


def composition(chosen, simple):
    files = {p.suffix:p for p in chosen.iterdir() if p.is_file()}
    require(set(files)==({'.pdf'} if simple else {'.pdf','.png','.svg'}), 'Missing composition figures')
    pdf = files['.pdf'].read_bytes()
    if simple:
        return physical(None, pdf, None, 90, 84)
    svg = files['.svg'].read_bytes()
    facts = physical(svg, pdf, files['.png'].read_bytes(), 90, 84)
    root = ET.fromstring(svg)
    labels = [item.text for item in root.findall('{*}text')]
    require({'Na+K', 'Ca', '空位', '甲组', '乙组', '丙组'} <= set(labels), 'Components or groups missing')
    def xy(item):
        if item.tag.endswith('circle'):
            return float(item.get('cx')),float(item.get('cy'))
        points = [tuple(map(float, p.split(','))) for p in item.get('points').split()]
        return tuple(sum(vals)/len(vals) for vals in zip(*points))
    markers = [e for e in root if e.tag.endswith(('circle','polygon')) and e.get('stroke')=='#fff']
    data = [e for e in markers if xy(e)[1]<260]
    require(len(markers) == 8 and len(data) == 5 and len({m.get('fill') for m in data}) == 3,
            'Expected 5 points and three color/shape keys')
    for tri, m in zip(((.65,.13,.22),(.52,.37,.11),(.21,.69,.10),(.24,.21,.55),(.1,.1,.8)),
                      data, strict=True):
        left, right, top = tri
        x,y = xy(m)
        require(abs(x-(left*37.75+right*286.25+top*162))<.03 and
                abs(y-((left+right)*257.2+top*42))<.03, 'Left, right or top assignment changed')
    return {**facts,'points':len(data),'groups':3}


def color_check(z, data):
    conditions = json.loads(z.read("cie-conditions.json"))
    require([conditions[k] for k in ('illuminant','observer','unit','path_mm','confirmed')] ==
            ['D65','2','fraction',1,True], 'Wrong observer / signal / illuminant / path')
    values = csv_rows(z,'cie-integration.csv')
    require([int(v['nm']) for v in values] == list(range(360,831)), 'CIE grid incomplete')
    for ref in conditions["references"]:
        path = Path(__file__).resolve().parents[1] / 'assets/cie' / ref['file']
        require(sha256(path.read_bytes()).hexdigest()==ref['sha256'], 'Different CIE reference')
    rows = {r["对象"]:r for r in csv_rows(z,'table.csv')}
    source = rows['样品']
    total = 0
    for k in 'XYZ':
        s = math.fsum(float(v[k+'_contribution']) for v in values)
        total += s
        require(same(source[k],s),'Summed tristimulus contributions differ from results')
    for k in 'xy':
        require(same(source[k],float(source[k.upper()])/total), 'Wrong chromaticity')
    white = rows['参比白']
    require(same(white['Y'],100) and same(white['x'],.31273,5e-5) and
            same(white['y'],.32902,5e-5), 'D65/2° white is inconsistent')
    require(same(data['colorimetry']['lab'][0], source['L*']) and
            same(source['L*'], 71.93248, 1e-4), 'Unexpected Lab result')
    return {'samples':len(values),'white_xy':[float(white[k]) for k in 'xy'],
            'sample_lab':[float(source[k+'*']) for k in 'Lab']}


def raman(z, record, prefix):
    data = record['data']
    require(data['workspace']['points']==600 and
            all(len(s['x'])==len(s['y'])==600 for s in data['series']), 'Decimated calculation')
    key = 'center' if record['operation']=='fit' else 'x'
    rows = csv_rows(z, prefix+'table.csv')
    actual = [float(r[key]) for r in rows]
    book = read_excel(z,prefix+'table.xlsx')
    require(len(rows)==len(data['rows'])==2 and
            all(same(v,k[key]) for v,k in zip(actual,data['rows'],strict=True))
            and all(any(isinstance(k,(float,int)) and same(k,v) for row in book for k in row)
                    for v in actual), 'Peak coordinates changed in an output')
    if key=='x':
        require(actual==[449,692], 'Peak pick positions changed')
        return {'picked_cm-1':actual}
    require(record['params']['shape']=='gaussian' and all(same(a,b,.001) for a,b in zip(actual,(450,690))),
            'Gaussian fit missed the synthetic centers')
    measured, fit = data['series'][:2]
    residual = [x-y for x,y in zip(measured['y'],fit['y'],strict=True)]
    require(all(same(a,b) for a,b in zip(residual,data['residual']['y'],strict=True))
            and same(math.fsum(v*v for v in residual),data['fit_diagnostics']['rss']),
            'Residual does not agree with measured minus fitted')
    require({prefix+'fit-'+key+'.csv' for key in ('covariance','correlation','parameters')}
            <=set(z.namelist()), 'Missing fit diagnostics')
    return {'fit_cm-1':actual,'residual_points':len(residual)}


def report_image(chosen):
    import base64
    files = list(chosen.glob('*.html'))
    require(len(files)==1, 'Expected one standalone report')
    body = files[0].read_text('utf-8-sig')
    events = lines(chosen.parent/'events.jsonl')
    [report] = [v for v in events if v.get('kind')=='report' and v.get('action')=='preview']
    [reviewed] = report['results']
    [preview] = [v for v in events if v.get('kind')=='publication' and v.get('action')=='preview']
    shown = preview['results'][0]
    require(reviewed['figure'] and reviewed['method']=='spectral_stats' and
            len(reviewed['inputs'])==12 and
            all(reviewed[k]==shown[k] and reviewed[k] in body for k in ('id','sha256')),
            'Report lost its figure or changed the reviewed result')
    require(all(label in body for label in ['图 1', 'PC1','PC2','101 个共同坐标',
            '拉曼光谱主成分分析（合成数据）', *[v['name'] for v in reviewed['inputs']]]),
            'PCA or the 12 inputs missing from the report')
    [picture] = re.findall(r'<img [^>]*src="data:image/png;base64,([^"]+)"', body)
    raw = base64.b64decode(picture, validate=True)
    with Image.open(BytesIO(raw)) as im:
        require(im.width>=500 and im.height>2*im.width, 'Wrong preview resolution')
        for i in range(3):
            region = im.crop((0, i*im.height//3, im.width,(i+1)*im.height//3))
            require(region.convert('L').getextrema()[0]<128, 'Empty embedded PCA panel')
        return {'report_figures':1, 'panel_count':3, 'sample_spectra':len(reviewed['inputs']),
                'embedded_pixels':list(im.size),'embedded_sha256':sha256(raw).hexdigest()}


def verify(case, chosen):
    require(case in CASES, 'Unknown paper scenario')
    chosen = Path(chosen)
    for module in (spectra, grid, crystal):
        if case in module.CASES:
            return module.verify(case, chosen)
    if case=='pca_report':
        return report_image(chosen)
    if case in {'composition','ternary'}:
        return composition(chosen, case=='composition')
    files = list(chosen.iterdir())
    require(len(files)==1 and files[0].suffix=='.zip', 'Expected one export')
    with ZipFile(files[0]) as z:
        manifest = json.loads(z.read('manifest.json'))
        checks = manifest['sha256']
        require(len(z.namelist())==len(checks)+1 and
                set(z.namelist())==set(checks)|{'manifest.json'}, 'Incomplete manifest')
        for name, digest in checks.items():
            require(sha256(z.read(name)).hexdigest()==digest, 'Unexpected bytes in '+name)
        multiple = case=='panels'
        out = physical(z.read('figure.svg'), z.read('figure.pdf'), z.read('figure.png'),
                       180 if multiple else 85, 150 if multiple else None)
        out['verified_files'] = len(checks)
        if multiple:
            layout = json.loads(z.read('layout.json'))
            panels = manifest['panels']
            require(len(panels)==2 and layout['panels']==panels and
                    panels[0]['result']!=panels[1]['result'], 'Incorrect panel references')
            for panel, letter, op, x in zip(panels, 'AB', ('fit','peaks'), (0,90), strict=True):
                prefix = letter+'/'
                record = json.loads(z.read(prefix+'record.json'))
                require([panel[k] for k in ('letter','x','y','w','h','result','version')] ==
                        [letter,x,0,90,150,record['id'],record['params']['provenance']['version']]
                        and record['project']==manifest['project'] and record['operation']==op,
                        'Panel placement or data version mismatch')
                out[letter] = raman(z, record, prefix)
            return out
        record = json.loads(z.read('record.json'))
        origin = record['params']['provenance']
        op = 'colorimetry' if case=='cie' else case
        require(record['project']==manifest['project'] and record['id']==manifest['result']
                and op==manifest['method']==record['operation']==origin['method']
                and origin['inputs']==manifest['inputs'] and origin['version']==manifest['version'],
                'Inconsistent source or version')
        if case=='fit':
            labels = z.read('figure.svg').decode('utf8')
            require(manifest['style']['appearance']['peakLabels']=='position' and all(
                '<!-- '+v+' -->' in labels for v in ('450','690','残差')),
                'Missing fitted wavenumbers or residual panel')
        out.update(color_check(z, record['data']) if case=='cie' else raman(z,record,''))
        return out


def lines(path):
    return [json.loads(v) for v in path.read_text('utf-8-sig').splitlines() if v.strip()]


def check(case, walk):
    """Require a complete walk from the home screen to the user's save choice."""
    steps = json.loads((walk/'steps.json').read_text('utf8'))
    n = len(steps)
    require(n>1 and steps[0]['action'][0]=='home' and (walk/'private').is_file()
            and int((walk/'complete').read_text())==n
            and 'All tests passed!' in (walk/'tester.log').read_text('utf8'),
            'Walk did not complete in a private desktop')
    for i, step in enumerate(steps):
        token = f'{i:03d}'
        done = json.loads((walk/(token+'.done')).read_text('utf8'))
        require(done == {'id': token, 'action':step['action']}, 'Failed action '+token)
        with Image.open(walk/(token+'.png')) as image:
            require(image.format=='PNG' and min(image.size)>300, 'Missing screenshot '+token)
            image.verify()
    events = lines(walk/'events.jsonl')
    problems = [e for e in events if any(k in e for k in ('error','framework_issue','failed'))]
    cancelled = [i+1 for i, step in enumerate(steps) if step.get('cancelSave')]
    require(all(e.get('error')=='ExportCancelled' and 'framework_issue' not in e and 'failed' not in e
                for e in problems) and [e['step'] for e in problems]==cancelled,
            'Unexpected error or missing cancellation')
    choice = walk/'chosen'
    files = sorted(choice.iterdir())
    require(files and all(f.is_file() and not f.is_symlink() for f in files), 'Unexpected output')
    dialogs = lines(walk/'dialogs.jsonl')
    require(all(r['dialog']=='save' and r['folder'] is False for r in dialogs)
            and len(dialogs)==len(files)+len(cancelled), 'Unexpected save dialog count')
    # Both cancellation cases request the same name again before saving.
    if cancelled:
        require(len(cancelled)==1 and dialogs[0]==dialogs[1], 'Changed suggestion after cancellation')
    require(sorted(r['suggested'] for r in dialogs[len(cancelled):]) == sorted(f.name for f in files),
            'Incorrect output names or cancelled file created')
    return {'case':case, 'steps':n,'save_prompts':len(dialogs),'cancelled':len(cancelled),
            'facts':verify(case,choice),'sha256':{f.name:sha256(f.read_bytes()).hexdigest() for f in files}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',type=Path)
    parser.add_argument('--case', choices=sorted(CASES))
    parser.add_argument('--all',action='store_true',help='Require all scenarios in one clean batch')
    parser.add_argument('--report',type=Path)
    args = parser.parse_args()
    paths = ({args.case:args.stage/'walk'} if args.case else
             {p.name[5:]:p for p in args.stage.glob('walk-*') if p.is_dir()})
    require(paths and (not args.all or set(paths)==CASES),'Incomplete GUI test set')
    report = []
    failures = []
    for case, walk in sorted(paths.items()):
        try:
            row = check(case,walk)
            print(case, 'OK',row['steps'])
            report.append(row)
        except Exception as ex:
            print(case, type(ex).__name__, str(ex))
            failures.append(case)
    if failures:
        raise SystemExit('FAIL: '+', '.join(failures))
    result = {'cases':len(report),'steps':sum(x['steps'] for x in report),
              'save_prompts':sum(x['save_prompts'] for x in report),
              'cancelled':sum(x['cancelled'] for x in report),'verified':report}
    if args.report:
        args.report.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('PASS',result['cases'],'scenarios,',result['steps'],'actions')


if __name__=='__main__':
    main()
