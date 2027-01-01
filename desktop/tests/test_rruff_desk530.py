"""Offline RRUFF contracts. All files and record contents are synthetic."""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO, StringIO
import csv
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

from server.export_destination import destination
from server import export_prompt
from workbench import (reference_desk523 as desk, reference_online523 as web,
                       rruff_desk as rd, rruff_formats as formats, rruff_library as library,
                       rruff_site as site)

BASE='https://www.rruff.net/'
N0='Cordierite__R040081-3__Raman__514__0-000__Raman_Data_Processed__SYN.txt'
N45=N0.replace('0-000','45-000__ccw')
SPECTRUM=b"""##NAMES=Cordierite
##RRUFFID=R040081
##FILETYPE=Raman
##LOCALITY=synthetic fixture, not a measurement
##XUNITS=cm-1
##YUNITS=counts
##NPOINTS=4
100.10, 1.0000
102.20, 2.0000
109.90, -1.5
111.01, 0.0
##END=
"""
CIF=b"""data_Synthetic
_database_code_amcsd 0000556
_chemical_name_mineral 'Cordierite'
_chemical_formula_sum 'Si O'
_cell_length_a 5
_cell_length_b 6
_cell_length_c 7
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_symmetry_space_group_name_H-M 'P 1'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
Si1 Si 0.120(4) 0 0 1
O1 O 0.4 0 0 0.5
"""
def call(store, op, **body):
    return desk.handle(store,dict(action="rruff",op=op,**body))

def links(*names):
    return ('<body>'+''.join('<a href="/test/'+n+'">'+n+'</a>' for n in names)+'</body>').encode()

def archive(files):
    output=BytesIO()
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in files.items():
            z.writestr(name,data)
    return output.getvalue()

def ref(v):
    return {key:v[key] for key in ("handle","name","sha256")}

class RruffDesk(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory(prefix='rruff-qa-')
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)
        self.store=SimpleNamespace(path=self.path/'空样品库'/'projects.sqlite3')
        self.other=SimpleNamespace(path=self.path/'isolated'/'projects.sqlite3')
        self.folder=self.path/'选择 中文 目录'
        self.folder.mkdir()
        initial=set(rd._leases)
        self.addCleanup(lambda:[rd._discard(s) for k,s in list(rd._leases.items()) if k not in initial])
        self.enterContext(patch.object(site,'_limited_until',0))
        self.enterContext(patch.object(web,'ApprovedFetch',side_effect=AssertionError('no internet')))

    def act(self,op,**body):
        result=call(self.store,op,**body)
        json.dumps(result,allow_nan=False)
        return result

    def search(self,query='堇青石',dataset='samples',html=None):
        p=self.act('plan',dataset=dataset,query=query)
        with patch.object(site,'get',return_value=html or links(N0,N45)):
            return self.act('search',dataset=dataset,term=p['term'],query=query,confirm=True)

    def staged(self,name=N45,data=SPECTRUM,*,size=None,query='堇青石',dataset='samples'):
        s=self.search(query,dataset)
        offer=self.act('offer',session=s['session'],origin=BASE+'test/'+name+'?ticket=transient',
                       filename=name,confirm=True)
        Path(offer['stage']).write_bytes(data)
        return self.act('finish',handle=offer['handle'],size=len(data) if size is None else size)

    def save(self,row,name=None):
        with destination(self.folder/(name or row['name'])):
            return self.act('save',**ref(row))

    def test_search_and_consent(self):
        for query,term in [('堇青石','Cordierite'),('Cordierite','Cordierite'),('r040081','R040081'),('R040081-3','R040081-3')]:
            value=self.search(query)
            self.assertEqual((value['access'],value['term'],value['url']),('direct',term,BASE+term.split('-')[0]))
            self.assertEqual([a['name'] for a in value['items']],[N0,N45])
        for query in ['https://example.org',r'D:\user\secret','a@b.c','\n','']:
            with self.assertRaises(ValueError):
                self.act('plan',query=query,dataset='samples')
        for consent in [{},{'confirm':'true'},{'confirm':False},{'confirm':True,'term':'Different'}]:
            with self.assertRaises(ValueError):
                self.act('search',query='堇青石',dataset='samples',**consent)
        for dataset,path in site.PAGES.items():
            value=self.act('plan',dataset=dataset,query='',advanced=True)
            self.assertEqual(value['url'],site.ORIGIN+path)
        self.assertFalse(self.store.path.parent.exists())

    def test_odr_selected_record_and_download_identity(self):
        s=self.search('r040081.3',html=links(N0,N0.replace('-3','-30')))
        self.assertEqual((s['term'],s['url']),('R040081-3',BASE+'R040081'))
        self.assertEqual([v['name'] for v in s['items']],[N0])
        req=dict(session=s['session'],origin=BASE+'odr/view/downloadfile/107580',
                 officialFile='107580',officialKind='odr',selectedRecord='R040081-3',
                 confirm=True,filename=N0)
        for change in (dict(officialFile='107582'),dict(officialFile=107580),
                       dict(officialKind='image'),dict(officialFile='../107580'),
                       dict(selectedRecord='R040081-30'),dict(selectedRecord='R040081'),
                       dict(filename=N0.replace('-3','-30'),selectedRecord='R040081-30')):
            with self.assertRaises(ValueError):
                self.act('offer',**{**req,**change})
        slot=self.act('offer',**req)
        Path(slot['stage']).write_bytes(SPECTRUM.replace(b'R040081',b'R040081-30'))
        with self.assertRaises(ValueError):
            self.act('finish',handle=slot['handle'])
        slot=self.act('offer',**req)
        Path(slot['stage']).write_bytes(SPECTRUM)
        self.assertEqual(self.act('finish',handle=slot['handle'])['record'],'R040081-3')

    def test_ids_hosts_and_paging(self):
        many=links(N0,N0.replace('-3','-30'),N0.replace('-3','-1'))
        nextlink=b'<a rel="next" href="/odr/rruff_sample/?page=2">Next</a>'
        source=many+nextlink+b'<a href="https://example.org/'+N45.encode()+b'">bad</a>'
        s=self.search('R040081-3',html=source)
        self.assertEqual([r['name'] for r in s['items']],[N0])
        base=self.search('R040081',html=source)
        self.assertEqual(len(base['items']),3)
        with patch.object(site,'get',return_value=links(N45)):
            page=self.act('page',session=s['session'],id=s['next'],confirm=True)
        self.assertEqual(page['items'][0]['name'],N45)
        for op,args in [('fetch',{'id':s['next']}),('page',{'id':s['items'][0]['id']}),
                        ('fetch',{'id':base['items'][0]['id']}),('fetch',{'id':'http://localhost/'})]:
            with self.assertRaises(ValueError):
                self.act(op,session=s['session'],confirm=True,**args)
        for origin in ['https://rruff.net.fake.org/data.txt','http://www.rruff.net/a.cif',
                       BASE+'%2e%2e/data.txt','file:///a.cif','https://www.rruff.net@other.org/',
                       'https://example.org/','https://localhost:1234/']:
            with self.assertRaises(ValueError):
                self.act('offer',session=s['session'],filename=N0,origin=origin,confirm=True)

    def test_download_cancel_store_and_offline_reopen(self):
        s=self.search('堇青石')
        with patch.object(site,'get',return_value=SPECTRUM) as get:
            record=self.act('fetch',session=s['session'],id=s['items'][1]['id'],confirm=True)
        get.assert_called_once_with(BASE+'test/'+N45)
        self.assertEqual(record['record'],'R040081-3')
        self.assertEqual((record['processing'],record['direction'],record['wavelength']),('processed','45-000 ccw','514 nm'))
        self.assertEqual(record['details']['rawRows']['rows'][0],['100.10','1.0000'])
        self.assertEqual(record['details']['bounds'],[100.1,-1.5,111.01,2.0])
        self.assertEqual(self.act('list')['items'],[])
        with self.assertRaises(ValueError):
            self.act('save',path=str(self.folder/'bypass.txt'),**ref(record))
        self.assertEqual(list(self.folder.iterdir()),[])
        receipt=self.save(record,'堇青石 45.txt')
        chosen=Path(receipt['path'])
        self.assertEqual(chosen.read_bytes(),SPECTRUM)
        self.assertEqual(sha256(SPECTRUM).hexdigest(),record['sha256'])
        self.assertTrue(receipt['registered'])
        self.act('discard',handle=record['handle'])
        for q in ('堇青石','Cordierite','R040081','R040081-3','45-000'):
            self.assertEqual(len(self.act('list',query=q)['items']),1)
        for q in ('R040081-30','R040082','0-000'):
            self.assertFalse(self.act('list',query=q)['items'])
        self.assertEqual(call(self.other,'list')['items'],[])
        key=receipt['item']['key']
        with self.assertRaises(ValueError):
            call(self.other,'open',key=key)
        reopened=call(SimpleNamespace(path=self.store.path),'open',key=key)
        self.assertTrue(reopened['offline'])
        self.assertEqual(record['details'],reopened['details'])
        self.assertEqual(len(list(self.folder.iterdir())),1)
        removed=self.act('remove',key=key,sha256=record['sha256'])
        self.assertTrue(removed['removed'])
        self.assertEqual(chosen.read_bytes(),SPECTRUM)
        self.assertFalse(self.act('list')['items'])

    def test_registration_retry_versions_and_stale_reference(self):
        row=self.staged()
        self.assertNotIn('transient',json.dumps(row))
        with patch.object(library,'register',side_effect=sqlite3.OperationalError('locked')):
            saved=self.save(row)
        path=Path(saved['path'])
        self.assertFalse(saved['registered'])
        self.assertEqual(path.read_bytes(),SPECTRUM)
        ack=self.act('retry',**ref(row))
        self.assertTrue(ack['registered'])
        duplicate=self.staged()
        self.assertEqual(duplicate['existing']['key'],ack['item']['key'])
        other=self.staged(N0)
        self.assertIsNone(other['existing'])
        newer=self.staged(data=SPECTRUM.replace(b'2.0000',b'4.5000'))
        self.assertIsNone(newer['existing'])
        with destination(self.folder,True):
            result=self.act('saveMany',items=[ref(other),ref(newer),dict(ref(row),sha256='wrong')])
        self.assertEqual([r.get('registered') for r in result['items']],[True,True,None])
        self.assertEqual(len(self.act('list')['items']),3)
        self.assertEqual(path.read_bytes(),SPECTRUM)
        path.write_bytes(SPECTRUM.replace(b'2.0000',b'3.0000'))
        with self.assertRaisesRegex(ValueError,'缺失'):
            self.act('open',key=ack['item']['key'])
        with self.assertRaisesRegex(ValueError,'不符'):
            library.register(self.store,path,ack['item'])
        path.unlink()
        with self.assertRaises(ValueError):
            self.act('open',key=ack['item']['key'])
        self.assertEqual(len(list(self.folder.iterdir())),2)

    def test_invalid_received_content_is_not_savable(self):
        for name,data,size in [
            (N45,b'<!DOCTYPE HTML>Confirm you are human',None),
            (N45,SPECTRUM,32768),
            (N45,SPECTRUM.replace(b'R040081',b'R040082'),None),
            (N45,SPECTRUM.replace(b'NPOINTS=4',b'NPOINTS=99'),None),
            ('R040081-4.txt',SPECTRUM,None),
            ('a.pdf',b'%PDF-1.5 broken',None),
            ('a.cif',b'a,b\n1,2\n',None),
            ('a.txt',b'\x00\x01',None)
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.staged(name,data,size=size,query='R040081-3')
        self.assertFalse(self.act('list')['items'])
        self.assertEqual(list(self.folder.iterdir()),[])

    def test_cif_ordinal_precision_and_merged_records(self):
        plan=self.act('plan',query='0000556',dataset='samples')
        self.assertEqual(plan['dataset'],'amcsd')
        row=self.staged('0000556.cif',CIF,query='0000556')
        self.assertEqual(row['record'],'0000556')
        self.assertEqual(row['mineral'],'Cordierite')
        d=row['details']
        self.assertEqual(d['kind'],'structure')
        self.assertEqual(list(d['cell']),[5,6,7,90,90,90])
        self.assertEqual(len(d['geometry']['atoms']),2)
        self.assertEqual(d['siteRows'][0][2],'0.120(4)')
        self.assertEqual(d['siteRows'][1][-1],'0.5')
        ack=self.save(row)
        saved=self.act('open',key=ack['item']['key'])
        self.assertEqual(saved['details']['cell'],d['cell'])
        self.assertEqual(len(self.act('list',query='0000556')['items']),1)
        with self.assertRaises(ValueError):
            self.staged('0000557.cif',CIF,query='0000556')
        second=CIF.replace(b'0000556',b'0000557')
        combined=self.staged('amcsd.cif',CIF+second,dataset='amcsd')
        self.assertEqual(combined['details']['count'],2)
        view=self.act('segments',query='0000557',**ref(combined))
        self.assertEqual(view['members'][0]['index'],1)
        child=self.act('segment',index=1,**ref(combined))
        self.assertEqual(child['sha256'],sha256(second).hexdigest())
        self.assertEqual(child['record'],'0000557')

    def test_spectrum_values_and_extrema(self):
        raw=('##XUNITS=nm\n##YUNITS=%T\n'+'\n'.join(f'{5001-i}, {10000 if i==2602 else -i}.0030' for i in range(5001))).encode()
        row=self.staged('Cordierite__Infrared.txt',raw)
        d=row['details']
        self.assertLessEqual(len(d['points']),2400)
        self.assertEqual((d['x'],d['y'],d['count']),('nm','%T',5001))
        self.assertEqual(d['points'][0][0],5001)
        self.assertEqual(d['points'][-1][0],1)
        self.assertIn([2399,10000.003],d['points'])
        self.assertEqual(self.act('rows',offset=2600,**ref(row))['rows'][2],['2399','10000.0030'])
        self.assertIsNone(self.act('rows',offset=5000,**ref(row))['next'])
        with self.assertRaises(ValueError):
            self.act('rows',offset=-1,**ref(row))

    def test_zip_filter_and_member_safety(self):
        data=archive({'dir/'+N0:SPECTRUM,'dir/'+N45:SPECTRUM,'cifs/0000556.cif':CIF})
        row=self.staged('Raman.zip',data,dataset='packs')
        self.assertEqual(row['details']['count'],3)
        page=self.act('members',query='堇青石',**ref(row))
        self.assertEqual(page['count'],2)
        member=self.act('member',index=1,**ref(row))
        self.assertEqual(member['direction'],'45-000 ccw')
        self.assertEqual(member['member'],row['sha256']+':1')
        with self.assertRaises(ValueError):
            self.act('member',index=123,**ref(row))
        for raw in (data[:-10],archive({'../bad.txt':b'bad'}),
                    archive({'a/one':b'a','A/ONE':b'b'}),archive({'z:/test':b'a'})):
            with self.assertRaises(ValueError):
                self.staged('bad.zip',raw,dataset='packs')
        self.assertFalse(self.act('list')['items'])

    def test_rate_limit_and_access(self):
        for exc,state in [(web.VerificationRequired(),'verification'),(web.NetworkUnavailable(),'network')]:
            with patch.object(site,'get',side_effect=exc):
                s=self.act('search',query='堇青石',term='Cordierite',confirm=True,dataset='samples')
                self.assertEqual(s['access'],state)
        with patch.object(web,'ApprovedFetch',return_value=unittest.mock.Mock(side_effect=web.ProviderBusy('37'))) as req:
            for _ in range(2):
                with self.assertRaises(web.ProviderBusy):
                    self.act('search',query='堇青石',term='Cordierite',confirm=True,dataset='samples')
            self.assertEqual(req.call_count,1)

    def test_replayed_cursor_and_link_identity(self):
        initial=links(N0)+b'<link rel="next" href="/odr/rruff_sample?page=2">'
        s=self.search('R040081',html=initial)
        self.assertEqual(s['items'][0]['direction'],'0-000')
        second=links(N0+'?ticket=ignored',N45)+b'<a rel="next" href="/R040081">Next</a>'
        with patch.object(site,'get',return_value=second) as read:
            def page():
                return self.act('page',session=s['session'],id=s['next'],confirm=True)
            v=page()
            self.assertEqual(page(),v)
        self.assertEqual(read.call_count,1)
        self.assertIsNone(v['next'])
        self.assertEqual([r['direction'] for r in v['items']],['45-000 ccw'])
        self.assertNotIn('ticket',json.dumps(v))
        distinct=links(N0+'?file_id=1',N0+'?file_id=2',N0+'?file_id=2&ticket=volatile')
        self.assertEqual(len(self.search('R040081',html=distinct)['items']),2)

    def test_real_empty_requires_positive_evidence(self):
        for html,state in [(b'<body><main>No matching records found.</main></body>','empty'),
                           (b'<body>Welcome to RRUFF</body>','form'),
                           (b'<body><script>No results</script><template>No records</template></body>','form'),
                           (b'<body><span hidden>No results</span><div style="display:none">No records</div></body>','form'),
                           (b'<body>Verify you are a human<p>No records</p></body>','verification')]:
            with self.subTest(html=html):
                self.assertEqual(self.search(html=html)['access'],state)
        self.assertEqual(self.search('0000556',html=b'<body>No results</body>')['access'],'form')

    def test_direct_cif_and_packages_use_only_published_anchors(self):
        s=self.search('0000556',html=links('0000557.cif','0000556.cif','00005560.cif'))
        self.assertEqual((s['dataset'],s['access']),('amcsd','direct'))
        self.assertEqual([v['record'] for v in s['items']],['0000556'])
        with patch.object(site,'get',return_value=CIF) as read:
            row=self.act('fetch',session=s['session'],id=s['items'][0]['id'],confirm=True)
        read.assert_called_once_with(BASE+'test/0000556.cif')
        saved=self.save(row)
        self.assertEqual(Path(saved['path']).read_bytes(),CIF)
        self.act('discard',handle=row['handle'])
        reopened=self.act('open',key=saved['item']['key'])
        self.assertEqual(reopened['sha256'],row['sha256'])
        for key in ('cell','formula','group','siteRows','text'):
            self.assertEqual(reopened['details'][key],row['details'][key])
        # Every open receives its own transient view ID for measuring points.
        for key in ('atoms','bonds','polys'):
            self.assertEqual(reopened['details']['geometry'][key],row['details']['geometry'][key])
        packs=self.search('','packs',links('Raman.zip','photos.zip','logo.png'))
        self.assertEqual([v['name'] for v in packs['items']],['Raman.zip','photos.zip'])
        with patch.object(site,'get',side_effect=AssertionError("advanced form only")):
            p=self.act('search',dataset='amcsd',query='0000556',term='0000556',advanced=True,confirm=True)
        self.assertEqual(p['access'],'form')

    def test_exact_archive_compound_filter_and_direction_validation(self):
        names=(N0,N45,N45.replace('-3','-30'),N0.replace('0-000','90-000'),N45.replace('ccw','cw'))
        data=archive({'dir/':b'',**{'dir/'+name:SPECTRUM for name in names}})
        bundle=self.staged('archive.zip',data,dataset='packs')
        self.assertEqual(bundle['details']['total'],len(names))
        for query,hits in [('R040081',5),('R040081-3',4),('514 nm 0-000',1),
                           ('堇青石 R040081-3 514 nm 45-000 ccw',1),('cw',1)]:
            with self.subTest(query=query):
                page=self.act('members',query=query,**ref(bundle))
                self.assertEqual(page['count'],hits)
        for name,value in ((N0,'DIRECTION=45-000 ccw'),(N45,'ORIENTATION=45-000 cw'),
                           (N45,'RAMAN WAVELENGTH=785 nm')):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.staged(name,b'##'+value.encode()+b'\n'+SPECTRUM)
        self.assertFalse(site.filter_terms('514 nm')('sample__514.5__raw'))
        self.assertTrue(site.filter_terms('514 nm')('sample__514.0__raw'))

    def test_plain_values_require_a_single_unscaled_series(self):
        plain=b'##XYDATA=(XY..XY)\n##YFACTOR=1.0\n100.0 1.20\n110.0 1.77\n'
        data=self.staged(N45,plain)['details']
        self.assertEqual(data['kind'],'spectrum')
        self.assertEqual(data['rawRows']['rows'][1],['110.0','1.77'])
        self.assertIn('未标单位',data['y'])
        for raw in (plain.replace(b'YFACTOR=1.0',b'YFACTOR=0.01'),
                    plain+b'##END=\n500.0 3.35\n',
                    plain+b'missing data\n500.0 3.35\n'):
            self.assertNotEqual(self.staged(N45,raw)['details']['kind'],'spectrum')
        with self.assertRaises(ValueError):
            self.staged(N45,SPECTRUM+b'##RRUFFID=R040082\n')

    def test_ima_quoted_table_paging_and_offline_filter(self):
        records='Name,Formula,Notes\r\n' + ''.join(
            f'Cordierite,SiO2,"row{i},\r\nword"\r\n' for i in range(105))
        raw=('\ufeff'+records+'Quartz,SiO2,  retained  \r\n').encode()
        table=self.staged('IMA.csv',raw,dataset='ima')
        first=table['details']
        self.assertEqual((len(first['rows']),first['count'],first['next']),(100,106,99))
        self.assertEqual(first['rows'][1][2],'row0,\r\nword')
        second=self.act('table',offset=first['next'],**ref(table))
        self.assertEqual(second['rows'][0],first['rows'][0])
        self.assertEqual(second['rows'][1][2],'row99,\r\nword')
        self.assertEqual(second['rows'][-1][2],'  retained  ')
        self.assertIsNone(second['next'])
        saved=self.save(table)
        self.assertEqual(Path(saved['path']).read_bytes(),raw)
        reopened=self.act('open',key=saved['item']['key'])
        filtered=self.act('table',query='堇青石',**ref(reopened))
        self.assertEqual(filtered['count'],105)
        self.assertEqual(self.act('table',query='absent',**ref(reopened))['count'],0)
        with self.assertRaises(ValueError):
            self.act('table',offset=True,**ref(reopened))

    def test_ima_projection_all_filtered_records_and_csv_protection(self):
        text=StringIO(newline='')
        writer=csv.writer(text,delimiter='\t')
        writer.writerow(['Name','Name','中文列','Limit','Signal','Missing','Note'])
        for i in range(112):
            writer.writerow(['Cordierite','Mixed',f'合成{i}','<0.001','-2.40(4)','','  =1+2'])
        writer.writerow(['Quartz','Other','晶体','<1','0','','other'])
        raw=text.getvalue().encode()
        table=self.staged('IMA.tsv',raw,dataset='ima')
        self.assertEqual(table['details']['columns'][:2],['Name','Name'])
        args=dict(**ref(table),query='堇青石',columns=[0,2,3,4,5,6])
        target=self.folder/'选列表.csv'
        for bad in ([],[0,0],[True],[-1],[7],['2']):
            with self.subTest(columns=bad),destination(target),self.assertRaises(ValueError):
                self.act('columns',**(args|dict(columns=bad)))
        for change in (dict(sha256='wrong'),dict(query='absent')):
            with destination(target),self.assertRaises(ValueError):
                self.act('columns',**(args|change))
        self.assertFalse(target.exists())
        with destination(target):
            ack=self.act('columns',**args)
        payload=target.read_bytes()
        self.assertTrue(payload.startswith(b'\xef\xbb\xbf'))
        self.assertEqual(ack['source_sha256'],sha256(raw).hexdigest())
        self.assertEqual(ack['sha256'],sha256(payload).hexdigest())
        rows=list(csv.reader(StringIO(payload.decode('utf-8-sig'),newline='')))
        self.assertEqual(len(rows),113)
        self.assertEqual(rows[-1],['Cordierite','合成111','<0.001','-2.40(4)','',"'  =1+2"])
        self.assertFalse(self.act('list')['items'])
        self.assertEqual(Path(self.save(table)['path']).read_bytes(),raw)

    def test_powder_xy_origin_from_official_labels_and_conflicts(self):
        xy=b'##XUNITS=2 Theta\n##XRAY WAVELENGTH=1.5406 A\n1.000, 0.125\n2.001, 9.850\n'
        for name,origin in [('Xray_Data_XY_Processed.txt','calculated'),
                            ('Xray_Data_XY_RAW.txt','experimental'),
                            ('R040081__XRD__Processed.xy','unknown'),
                            ('R040081__XRD__Raw.xy','unknown'),
                            ('R040081__XRD__Measured.xy','experimental'),
                            ('R040081__XRD__Calculated.xy','calculated')]:
            with self.subTest(name=name):
                row=self.staged(name,xy)
                self.assertEqual(row['details']['origin'],origin)
                self.assertEqual(row['wavelength'],'1.5406 A')
                self.assertEqual(row['details']['rawRows']['rows'][0],['1.000','0.125'])
        bundle=self.staged('XY_Processed.zip',archive({'R040081.txt':xy}),dataset='packs')
        member=self.act('member',index=0,**ref(bundle))
        self.assertEqual(member['details']['origin'],'calculated')
        key=self.save(member)['item']['key']
        self.assertEqual(self.act('open',key=key)['details']['origin'],'calculated')
        conflict=self.staged('Xray_Data_XY_Processed.txt',b'##FILETYPE=Experimental XRD\n'+xy)
        self.assertEqual(conflict['details']['origin'],'conflict')
        self.assertIn('冲突',conflict['details']['warning'])

    def test_dif_amc_compilations_keep_block_bytes_and_record_ids(self):
        for kind in ('DIF','AMC'):
            first=b'Cordierite\nAMCSD #0000556\n1.234 4.560\n'
            second=b'Albite\nAMCSD #0000557\n2.222 5.555\n'
            merged=first+b'______________________\n'+second
            entry=self.staged(f'AMCSD_{kind}.txt',merged,dataset='amcsd')
            self.assertEqual(entry['details']['total'],2)
            page=self.act('segments',query='堇青石 0000556',**ref(entry))
            self.assertEqual(page['count'],1)
            child=self.act('segment',index=0,**ref(entry))
            self.assertEqual(child['record'],'0000556')
            self.assertEqual(child['sha256'],sha256(first).hexdigest())
            self.assertIn('AMCSD',child['details']['label'])
            self.assertEqual(child['details']['kind'],'text')
            self.assertEqual(Path(self.save(child)['path']).read_bytes(),first)
        quoted=CIF.replace(b'_database_code_amcsd',b'_note\n;\ndata_fake\n;\n_database_code_amcsd')
        self.assertIsNone(formats.segments(quoted,'0000556.cif'))
        multi=b'\xef\xbb\xbf'+CIF+CIF.replace(b'0000556',b'0000557')
        self.assertEqual(formats.segments(multi,'amcsd.cif')['total'],2)

    def test_tables_photos_and_source_specific_dif(self):
        from PIL import Image
        from openpyxl import Workbook
        buf=BytesIO()
        book=Workbook()
        book.active.append(['SiO2','FeO','MnO'])
        book.active.append(['<0.1',None,'1.0(4)'])
        book.create_sheet('calibration').append(['reference','known'])
        book.save(buf)
        row=self.staged('chemistry.xlsx',buf.getvalue())
        self.assertEqual(row['details']['rows'][1],['<0.1','','1.0(4)'])
        self.assertEqual(self.act('sheet',sheet=1,**ref(row))['rows'][0],['reference','known'])
        data=BytesIO()
        Image.new('RGB',(18,12),'white').save(data,'PNG')
        photo=self.staged('sample.png',data.getvalue())
        self.assertEqual((photo['details']['width'],photo['details']['height']),(18,12))
        self.assertEqual(photo['sha256'],sha256(data.getvalue()).hexdigest())
        for name,kind in [('R040081__XRD__DIF.txt','实验峰表'),('0000556.dif','AMCSD'),
                          ('R040081__Xray_Data_XY_RAW.xy','实验谱'),('R040081__Xray_Data_XY_Processed.xy','计算谱')]:
            d=self.staged(name,b'10 1\n12 2\n')['details']
            self.assertIn(kind,d['label'])
        self.assertEqual(self.staged('IMA.csv','Name,Formula\nCordierite,测试'.encode())['details']['rows'][1][1],'测试')

if __name__=='__main__':
    unittest.main()
