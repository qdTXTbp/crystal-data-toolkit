"""Check unedited official GSAS-II exports from synthetic face-centred cubic phases."""
import csv
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from verify_gsas_reference import CASES, HERE, exchange, generate, hashes, read_result
from workbench import publication
from workbench.gsas_exchange import exclusion_mask, profile_csv
from workbench.store import Projects

REF = HERE/'gsas_reference'


def require(value, what):
    if not value:
        raise AssertionError(what)


def validate(record, folder, zero, sigma):
    data = record['data']
    profile = data['gsas_profile']
    raw = list(csv.reader((folder/'raw.csv').read_text('ascii').splitlines()))[1:]
    ext = list(csv.reader((folder/'powder.csv').read_text('ascii').splitlines()))
    start = ext.index(['x', 'y_obs', 'weight', 'y_calc', 'y_bkg', 'Q'])+1
    require(len(profile) == 2201, 'incomplete profile')
    squares = []
    for i, (orig, point, source) in enumerate(zip(raw, profile, ext[start:], strict=True)):
        x, y, sd = map(float, orig)
        weight = 0 if y == 0 else 1/(sd**2 if sigma else y)
        require(point[:3] == [x, y, float('%.6g' % weight)], f'point or weight {i}')
        if folder.name == 'excluded' and 30 <= x <= 32:
            require(point[3:] == [None]*4 and all(source[j].lower()=='nan' for j in (0,3,4,5)),
                    f'missing mask at point {i}')
            continue
        q = 4*math.pi*math.sin(math.radians((x-zero)/2))/1.5406
        require(abs(point[5]-q) < 5.01e-6, f'Q at point {i}')
        require(point[:6] == list(map(float,source)), f'changed export {i}')
        error = y-float(source[3])
        require(point[-1] == error, f'residual {i}')
        if weight:
            squares.append(error**2)
    metrics = data['metrics']
    require(len(squares) == metrics['正权重点数'] == (2159 if folder.name=='excluded' else 2200), 'RMSE count')
    expected = math.sqrt(sum(squares)/len(squares))
    require(math.isclose(metrics['正权重点 RMSE'], expected, rel_tol=1e-11), 'RMSE')

    # Conventional Fm-3m monatomic cells. Allowed families in the 10–120° scan.
    families = {(1,1,1):8, (2,0,0):6, (2,2,0):12, (3,1,1):24,
                (2,2,2):8, (4,0,0):6, (3,3,1):24, (4,2,0):24}
    expected_hkl = {(n,hkl) for n in range(2) for hkl in families if n == 0 or sum(k*k for k in hkl)<=12}
    angles, spacings, widths = [], [], []
    for row in data['gsas_reflections']:
        n = row['phase_id']
        require(row['phase_name'] == ('Al','Ni')[n], 'phase mapping')
        hkl = tuple(sorted((abs(row[k]) for k in 'hkl'), reverse=True))
        expected_hkl.remove((n,hkl))
        require(families[hkl] == row['mult'], 'cubic multiplicity')
        d = (4.0495,3.5238)[n]/math.sqrt(sum(k*k for k in hkl))
        angle = math.degrees(2*math.asin(1.5406/(2*d)))+zero
        spacings.append(abs(d-row['d_A']))
        angles.append(abs(angle-row['two_theta_deg']))
        # Thompson–Cox–Hastings combination, using rounded CSV sig and gam (degrees).
        s = math.sqrt(8*math.log(2))*row['sig_deg']
        g = row['gam_deg']
        fwhm = (s**5+2.69269*s**4*g+2.42843*s**3*g**2+
                4.47163*s**2*g**3+0.07842*s*g**4+g**5)**.2
        widths.append(abs(fwhm-row['FWHM_deg']))
    require(not expected_hkl and len(angles)==13, 'reflection count')
    require(max(angles)<5.01e-6 and max(spacings)<5.01e-6 and max(widths)<2.5e-5, 'geometry or width')
    return dict(points=len(profile), used=len(squares), max_angle=max(angles), max_d=max(spacings),
                max_fwhm=max(widths), rmse=expected)


def fixture(folder, db, name, zero, sigma):
    generate(folder, zero)
    inputs = exchange(db, folder, sigma)
    for file in ('powder.csv','hkl.csv'):
        text = (REF/(name+'-'+file)).read_text('ascii')
        (folder/file).write_bytes(text.replace('\n','\r\n').encode('ascii'))
    require(hashes(folder) == json.loads((REF/'sha256.json').read_text('ascii'))[name], 'fixture digest')
    return inputs


class Reference(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=HERE)
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.db = Projects(self.path/'work.sqlite')

    def test_round_trip(self):
        for name, zero, sigma in CASES:
            with self.subTest(case=name):
                folder = self.path/name
                inputs = fixture(folder, self.db, name, zero, sigma)
                record = read_result(self.db, folder, *inputs)
                validate(record, folder, zero, sigma)
                params, data = record['params'], record['data']
                self.assertEqual(len(params['provenance']['inputs']),3)
                self.assertEqual(self.db.asset(*inputs[:2])['content'],(folder/'raw.csv').read_bytes())
                self.assertEqual(self.db.result(inputs[0],record['id'])['data'],data)
                self.assertEqual(self.db.calculate(*inputs[:2],'gsas_profile',params)['data'],data)
                raw = profile_csv(data['gsas_profile'])
                if name != 'excluded':
                    self.assertNotIn(b'excluded', raw)
                    continue
                self.assertEqual(data['metrics']['排除点数'],41)
                self.assertIn('排除',data['summary'])
                self.assertEqual(params['excluded_ranges'],[[30,32]])
                rows = list(csv.DictReader(StringIO(raw.decode('utf-8-sig'))))
                self.assertEqual(sum(int(v['included_in_rmse']) for v in rows),2159)
                self.assertEqual(rows[10]['excluded'],'0')
                for i in [400,420,440]:
                    self.assertEqual(rows[i]['x_source'],'original')
                    self.assertGreater(float(rows[i]['weight']),0)
                    self.assertEqual(rows[i]['excluded'],'1')
                    for key in ('y_calc','y_bkg','Q','observed_minus_calculated'):
                        self.assertEqual(rows[i][key],'')
                with ZipFile(BytesIO(publication.build(record,'fixture',{}))) as z:
                    self.assertEqual(z.read('gsas-profile.csv'),raw)
                    self.assertIn('gsas-reflections.csv',z.namelist())
                    self.assertIn('排除区',z.read('caption.txt').decode('utf8'))

    def test_never_guess_intervals_or_fill_partial_gaps(self):
        folder = self.path/'excluded'
        p, a, options = fixture(folder,self.db,'excluded',.036,True)
        table = (folder/'powder.csv').read_bytes()
        def store(raw):
            return self.db.import_file(p,'sample.csv','table',raw)['id']
        options['table']=store(table)
        for r in (None,[],[[30,31.95]],[[29.95,32]],[[30,32],[32,33]]):
            with self.subTest(r=r),self.assertRaisesRegex(ValueError,'排除区'):
                self.db.calculate(p,a,'gsas_profile',dict(options,excluded_ranges=r))
        for change in (b'nan,91,0.25,nan,nan,nan', b'30,90,0.25,nan,nan,nan',
                       b'nan,90,0.25,1,nan,nan', b'nan,90,-1,nan,nan,nan',
                       b'nan,90,0.25,nan,nan,2'):
            raw = table.replace(b'nan,90,0.25,nan,nan,nan',change,1)
            self.assertNotEqual(raw,table)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.db.calculate(p,a,'gsas_profile',dict(options,table=store(raw),excluded_ranges=[[30,32]]))
        self.assertFalse(self.db.overview(p)['results'])

    def test_declared_intervals(self):
        grid=[20+.25*i for i in range(12)]
        invalid=json.loads((HERE/'gsas_invalid_ranges.json').read_text('utf8'))
        self.assertEqual(len(invalid),12)
        for value in [*invalid, [[20,20],[20,21]], [[20,20]]*101, [[20,float('nan')]]]:
            with self.subTest(value=value),self.assertRaises(ValueError):
                exclusion_mask(grid,value)
        self.assertEqual(list(exclusion_mask(grid,[[20,20.25],[22,22]])),[1,1,0,0,0,0,0,0,1,0,0,0])
