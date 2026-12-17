"""Shared axes must refer to compatible physical measurements and visible pairs."""
import json
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from matplotlib.figure import Figure
from workbench import figures, tables, publication
from workbench.store import Projects


class FigureAxes(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory(dir=Path(__file__).parent))
        self.db = Projects(Path(folder)/'synthetic.sqlite3')
        self.project = self.db.create('组合图')["id"]
        self.serial = 0

    def plot(self, title='波长', unit='nm', *, quantity='', y='强度', log=False, pairs=None):
        self.serial += 1
        ident = self.db.import_file(self.project, 'table.csv', 'table',
                                    f"x,y\n1,{self.serial}".encode())["id"]
        asset = self.db.asset(self.project, ident)
        columns = [dict(role='X',unit=unit,quantity=quantity,axes={'xLog':log}),
                   dict(role='Y',unit='mV')]
        values = pairs or [(1,1),(2,2),(3,3),(4,4)]
        body = dict(project=self.project,asset=ident,action='save',sha256=asset['sha256'],
                    header=True,columns=columns,rows=[[title,y]]+[[str(x),str(v)] for x,v in values])
        derived = tables.handle(self.db,body)
        return self.db.calculate(self.project, derived["id"], 'sheet_plot',{})

    def spec(self, rows, **linked):
        return dict(project=self.project,width=180,height=95,linked=linked,
                    panels=[dict(result=r["id"],x=i*90,y=0,w=90,h=95) for i,r in enumerate(rows)])

    def test_shared_reference_cases(self):
        cases = json.loads(Path(__file__).with_name('axis_quantity_cases.json').read_text(encoding='utf8'))
        self.assertEqual(len(cases),8)
        for item in cases:
            with self.subTest(item=item):
                a,b = (self.plot(*item[k]) for k in ('a','b'))
                self.assertEqual(figures.axis_key(a,'x') == figures.axis_key(b,'x'), item['ok'])

    def test_preview_export_match_and_no_mutation(self):
        a = self.plot('raw A', quantity='Wavelength')
        b = self.plot('波长 [nm]')
        previous = deepcopy(a)
        spec = self.spec([a,b],x=[1.5,3.5],y=None)
        ranges = {}
        figures.build(self.db, spec, True, ranges)
        self.assertEqual(ranges['x']['basis'],'mixed')
        self.assertEqual(ranges['x']['unit'],'nm')
        self.assertEqual(ranges['y']['quantity'],'强度')
        with ZipFile(BytesIO(figures.build(self.db,spec,False))) as z:
            self.assertEqual(json.loads(z.read('layout.json'))['ranges'],ranges)
            self.assertIn('波长 (nm)',z.read('caption.txt').decode())
            self.assertEqual(json.loads(z.read('A/record.json')),previous)
        self.assertEqual(self.db.result(self.project,a['id']),previous)

    def test_ambiguous_or_conflicting_identity(self):
        for a,b in [(self.plot('X'),self.plot('X')),
                    (self.plot('拉曼位移','cm⁻¹'),self.plot('波数','cm-1')),
                    (self.plot('波长 [mV]'),self.plot('波长')),
                    (self.plot('波长',quantity='C1'),self.plot('波长'))]:
            with self.assertRaisesRegex(ValueError,'单位|物理量'):
                figures.build(self.db,self.spec([a,b],x=None),True)
        current = self.plot()
        current['data']['axis_columns']['x'][0]['quantity']='温度'
        with self.assertRaisesRegex(ValueError,'归档'):
            figures.axis_key(current,'x')

    def test_legacy_records_use_original_titles(self):
        old = self.plot('Raman shift (cm⁻¹)','cm⁻¹')
        del old['data']['axis_columns']
        self.assertEqual(figures.axis_key(old,'x'),figures.axis_key(self.plot('拉曼位移','cm-1'),'x'))
        self.assertNotEqual(figures.axis_key(old,'x'),figures.axis_key(self.plot('波数','cm-1'),'x'))

    def test_pair_visibility_and_annotation(self):
        a,b = self.plot(),self.plot()
        with self.assertRaisesRegex(ValueError,'实测点'):
            figures.build(self.db,self.spec([a,b],x=[1,2],y=[3,4]),True)
        a['data']['marks']=[dict(kind='text',x=4,y=4,text='ref')]
        axes = [Figure().subplots(),Figure().subplots()]
        for ax in axes:
            ax.set_xlim(1,4)
        with self.assertRaisesRegex(ValueError,'标注'):
            figures.link_axes(dict(linked={'x':[1,3]}),[a,b],[ax.figure for ax in axes])

    def test_auto_log_ticks_recomputed_after_link(self):
        rows = [self.plot(log=True,pairs=[(1,1),(1.01,2),(1.02,3),(2,4)]) for _ in range(2)]
        panels = [Figure(),Figure()]
        for r,fig in zip(rows,panels):
            publication.render(r['data'],[],[],publication.style({}),target=fig)
        figures.link_axes({'linked':{'x':[1,1.02]}},rows,panels)
        for fig in panels:
            self.assertGreaterEqual(sum(1<=tick<=1.02 for tick in fig.axes[0].get_xticks()),2)

    def test_high_precision_and_manual_ticks(self):
        axis=Figure().subplots().xaxis
        publication.narrow_log_ticks(axis,[464.000001,464.000002])
        self.assertEqual(len(set(axis.get_major_formatter().format_ticks(axis.get_majorticklocs()))),4)
        rows=[self.plot(log=True) for _ in range(2)]
        panels=[Figure(),Figure()]
        for r,fig in zip(rows,panels):
            r['data']['ticks']={'x':[1,2,3,4]}
            publication.render(r['data'],[],[],publication.style({}),target=fig)
        figures.link_axes({'linked':{'x':[1.5,3.5]}},rows,panels)
        self.assertEqual(list(panels[0].axes[0].get_xticks()),[1,2,3,4])

    def test_peak_table_scale_does_not_change_drawn_signal_unit(self):
        def signal(op,unit,divisor,prep=None):
            params = dict(provenance={'inputs':[{'sha256':'a'*64,'conditions':{'intensity_unit':unit}}]})
            if prep:
                params['preparation']=prep
            return figures.axis_key(dict(operation=op,params=params,
                data=dict(axis='拉曼位移',series=[{}],normalization=dict(divisor=divisor))),'y')
        self.assertEqual(signal('peaks','mV',200),signal('peaks','mV',30))
        self.assertNotEqual(signal('fit','mV',20),signal('fit','counts',20))
        self.assertNotEqual(signal('fit','mV',20),signal('fit','mV',20,dict(derivative=1)))
        self.assertNotEqual(signal('peaks','mV',20),signal('peaks','mV',20,dict(normalize='max')))
