"""GSAS single-bank fixed-width counts, end points, masks and weighting."""
import csv
import hashlib
from io import StringIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server import routes_desktop as routes, routes_files
from workbench import analysis, batches, gsas_std
from workbench.gsas_exchange import export_xye, profile_csv
from workbench.store import Projects

BANK = 'BANK 1 13 2 CONST 2400 5 0 0'
POINTS = [(1,0),(2,100),(3,600),(4,135),(5,180),(6,91),(7,148),(8,512),
          (9,132),(10,20),(11,42),(10,999999),(1,135)]
OPT = dict(confirmed=True, wavelength=1.909, channel=0)


def fixed(pairs=POINTS, bank=BANK):
    records = [''.join(f'{n:2}{y:6}' for n,y in pairs[i:i+10]) for i in range(0,len(pairs),10)]
    return ('trial\r\n'+bank+'\r\n'+'\r\n'.join(records)+'\r\n').encode('ascii')


def powder():
    rows = ['Histogram,trial','Instparm: Type,PNC','Instparm: Lam,1.909',
            'x,y_obs,weight,y_calc,y_bkg,Q']
    for i, (n,y) in enumerate(POINTS):
        x = (2400 + 5*i)/100
        q = 4*math.pi*math.sin(math.radians(x/2))/1.909
        w = 1/math.sqrt(y/n)**2 if y else 0
        rows.append(f'nan,{y},{w:.6g},nan,nan,nan' if i==2 else
                    f'{x},{y},{w:.6g},{y+2},1,{q:.6g}')
    return '\n'.join(rows).encode('ascii')


class Standard(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Projects(self.root/'project.sqlite')
        self.p = self.db.create('test')['id']
        for target, name, value in [(routes, 'store', self.db), (routes.settings, 'data_root', tmp.name)]:
            mock = patch.object(target, name, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)

    def add(self, raw, name='trial.raw'):
        key = self.db.import_file(self.p, name, 'xrd', raw)['id']
        return self.db.asset(self.p, key)

    def test_headers(self):
        headers = json.loads(Path(__file__).with_name('gsas_invalid_headers.json').read_text('utf8'))
        self.assertEqual(len(set(headers.values())), 12)
        for s in [*headers.values(), BANK+' ESD', BANK+' STD 1', BANK.replace('2400','17940'),
                  BANK.replace('2400','0'), BANK[:-1]+'1', BANK.replace('CONST','TIME_MAP')]:
            with self.subTest(s=s), self.assertRaises(ValueError):
                gsas_std.header(s)
        self.assertEqual(gsas_std.header(BANK), gsas_std.header(BANK+' STD'))

    def test_counts_and_padding(self):
        for pairs, bank, name in [(POINTS, BANK, 'a.RAW'),(POINTS+[(0,0)]*7,BANK+' STD','b.gsa'),
                                  (POINTS, BANK.replace(' 5 ',' 5.0 '), 'c.GsAs')]:
            raw = fixed(pairs, bank)
            a = self.add(raw,name)
            self.assertEqual(a['sha256'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(a['content'],raw)
            xs,ys,label,channel = analysis.selected_series(a,OPT)
            self.assertEqual(xs,[(2400+5*i)/100 for i in range(13)])
            self.assertEqual(ys,[y for _,y in POINTS])
            self.assertEqual((label,channel),('counts',0))
            self.assertEqual(analysis.preview(a,OPT)['series'][0]['y'][-1],135)
            with self.assertRaisesRegex(ValueError, '贡献数'):
                export_xye(a,dict(OPT,weights='counts'))
            data,n = export_xye(a,dict(OPT,weights='gsas_std'))
            self.assertEqual(n,13)
            points = data.decode('ascii').splitlines()[2:]
            self.assertEqual([list(map(float,row.split())) for row in points],
                             [[x,y,math.sqrt(y/m)] for x,(m,y) in zip(xs,POINTS,strict=True)])

    def test_reject_files(self):
        for raw in [b'RAW1\0\xff',fixed()+fixed(),fixed()[:-3],fixed(POINTS[:-1]),
                    fixed(POINTS+[(1,0)]), fixed(POINTS+[(0,2)]), fixed([(0,91)]+POINTS[1:]),
                    fixed([(2,-1)]+POINTS[1:]),fixed().replace(b'   135',b'  1.35',1),
                    fixed().replace(b'   135',b' 1  35',1),fixed().replace(b'1    ',b'1\t   ',1)]:
            with self.subTest(raw=raw[:44]), self.assertRaises(ValueError):
                self.add(raw)
        with self.assertRaises(ValueError):
            self.db.import_file(self.p,'trial.raw','raman',fixed())
        with self.assertRaises(ValueError):
            self.db.import_file(self.p,'trial.raw','xrd',fixed(),mapping={'x_column':1})
        self.assertFalse(self.db.overview(self.p)['assets'])

    def test_mixed_import(self):
        picker = routes_files.pick(dict(kind=['xrd'], dry=['1']))
        for suffix in gsas_std.SUFFIXES:
            self.assertIn('*'+suffix,picker['filetypes'][0][1])
            self.assertNotIn('*'+suffix,routes_files.pick(dict(dry=['1']))['filetypes'][0][1])
        raw, csvfile = self.root/'a.RAW', self.root/'b.csv'
        raw.write_bytes(fixed())
        csvfile.write_bytes(b'2theta,counts\n24,11\n25,21\n26,28\n')
        reply = routes.project_add(dict(project=self.p, paths=[str(raw),str(csvfile)], kind='xrd',
                                        mapping={'header':['2theta','counts'],'x_column':1,'y_columns':[2]}))
        self.assertEqual(reply['errors'],[])
        first,second = reply['added']
        self.assertEqual([first['name'],second['name']],['a.RAW','b.csv'])
        self.assertIsNone(self.db.asset(self.p, first['id'])['mapping'])
        self.assertIsNotNone(self.db.asset(self.p, second['id'])['mapping'])
        copy = Path(routes._materialize(self.db,self.p,first))
        self.assertEqual(copy.suffix.lower(),'.raw')
        self.assertEqual(copy.read_bytes(),fixed())

    def test_batch_template(self):
        key = self.add(fixed())['id']
        result = self.db.calculate(self.p,key,'peaks',{})
        template = batches.save(self.db,dict(project=self.p,result=result['id'],title='STD test'))
        info = batches.describe(self.db,self.p,template['id'])
        self.assertTrue(gsas_std.SUFFIXES.issubset(info['extensions']))
        self.assertEqual(info['items'][0]['reason'],'')

    def test_weighted_with_mask(self):
        asset = self.add(fixed())
        for changed in [powder().replace(b',100,0.02,',b',100,0.01,'),
                        powder().replace(b',600,0.005,',b',600,0.1,')]:
            self.assertNotEqual(changed,powder())
            table = self.db.import_file(self.p,'wrong.csv','table',changed)['id']
            with self.assertRaisesRegex(ValueError,'权重'):
                self.db.calculate(self.p,asset['id'],'gsas_profile',
                                  dict(OPT,table=table,excluded_ranges=[[24.1,24.1]]))
        table = self.db.import_file(self.p,'powder.csv','table',powder())['id']
        rec = self.db.calculate(self.p,asset['id'],'gsas_profile',
                                dict(OPT,table=table,excluded_ranges=[[24.1,24.1]]))
        data = rec['data']
        self.assertEqual(rec['params']['contribution_range'],[1,11])
        self.assertEqual(data['metrics']['正权重点数'],11)
        self.assertEqual(data['metrics']['正权重点 RMSE'],2)
        selected = [POINTS[1],*POINTS[3:]]
        wr = 100*math.sqrt(sum(4*n/y for n,y in selected)/sum(n*y for n,y in selected))
        self.assertAlmostEqual(data['metrics']['STD 逐点 Rwp (%)'], wr)
        out = profile_csv(data['gsas_profile'],data['gsas_contributions'])
        rows = list(csv.DictReader(StringIO(out.decode('utf-8-sig'))))
        self.assertEqual([int(r['std_contributions']) for r in rows], [n for n,_ in POINTS])
        self.assertEqual(rows[2]['excluded'],'1')
        self.assertEqual(rows[0]['included_in_rmse'],'0')
        self.assertEqual(rows[2]['y_calc'],'')
        self.assertEqual(float(rows[2]['std_sigma']),math.sqrt(200))
