"""Interactive handoff contracts. Synthetic data only, no web or browser."""
import base64
from hashlib import sha256
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from server.export_destination import destination
from workbench import reference_online523 as online, reference_desk523 as desk

RAW=b'{"PropertyTable":{"Properties":[{"CID":24261,"MolecularFormula":"O2Si"}]}}'


class Access(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.store=SimpleNamespace(path=self.root/"project.sqlite3")
        self.other=SimpleNamespace(path=self.root/"other.sqlite3")
        self.enterContext(patch.object(online.http.client,'HTTPSConnection',
                                      side_effect=AssertionError("No network")))

    def begin(self, action="online", *, status=403, interactive=True):
        def check(client,url):
            raise online.VerificationRequired("official access",target=url,status=status)
        req=dict(action=action,source="pubchem",confirm=True,interactive=interactive,
                 **({"id":"24261"} if action=="preview" else {"query":"CID 24261"}))
        with patch.object(online.ApprovedFetch,"__call__",check):
            result=desk.handle(self.store,req)
        gate=result['gate']
        self.assertEqual(gate["host"],"pubchem.ncbi.nlm.nih.gov")
        self.assertEqual(gate["url"],online._prop_url("cid/24261"))
        self.assertEqual(gate["operation"],action)
        self.assertEqual(gate["status"],status)
        return dict(action="resume",ticket=gate["ticket"],source="pubchem",operation=action,confirm=True)

    def payload(self,gate,raw=RAW,**args):
        return desk.handle(self.store, {**gate,**args,"data":base64.b64encode(raw).decode()})

    def test_401_403_and_html_challenge_restore_only_original_source(self):
        for status in (401,403,200):
            gate=self.begin(status=status)
            with self.assertRaises(ValueError):
                desk.handle(self.other,{**gate,"cancel":True})
            for change in (dict(source="cod"),dict(operation="preview")):
                with self.assertRaises(ValueError):
                    self.payload(gate,**change)
            result=self.payload(gate)
            self.assertEqual([v["id"] for v in result["items"]],["24261"])
            self.assertFalse(result["cached"] or result["stale"])
            with self.assertRaises(ValueError):
                self.payload(gate)

    def test_reject_wrong_identity_html_unrelated_payload_and_reuse(self):
        for data in [RAW.replace(b"24261",b"99999"),b"<html>login</html>",b" \xef\xbb\xbf<html>",
                     b'{"access":"denied"}',b'not JSON',b""]:
            gate=self.begin("preview")
            with self.assertRaises(ValueError):
                self.payload(gate,data)
            with self.assertRaises(ValueError):
                self.payload(gate)
        self.assertEqual(list(self.root.iterdir()),[])

    def test_native_download_original_and_derived_choice(self):
        gate=self.begin("preview")
        slot=desk.handle(self.store,{**gate,'reserve':True})
        stage=Path(slot['stage'])
        with self.assertRaises(ValueError):
            desk.handle(self.store,{**gate,'reserve':True})
        stage.write_bytes(RAW)
        v=desk.handle(self.store,{**gate,'size':len(RAW)})
        self.assertFalse(stage.exists())
        self.assertTrue(v['interactive'])
        self.assertEqual([c["format"] for c in v["choices"]],["json","csv"])
        digest=sha256(RAW).hexdigest()
        self.assertEqual(v["choices"][0]["sha256"],digest)
        req=dict(action="save",id="24261",source="pubchem",handle=v["handle"],format="json",sha256=digest)
        with destination(self.root/'selected.json'):
            desk.handle(self.store,req)
        self.assertEqual((self.root/'selected.json').read_bytes(),RAW)
        # A subsequent unauthenticated fetch cannot hit the protected preview.
        with self.assertRaises(online.VerificationRequired):
            self.begin("preview",interactive=False)

    def test_cancel_expiry_and_truncated_file(self):
        gate=self.begin("preview")
        self.assertTrue(desk.handle(self.store,{**gate,'cancel':True})['cancelled'])
        with self.assertRaises(ValueError):
            self.payload(gate)
        gate=self.begin("preview")
        with patch("workbench.reference_access530.time.monotonic",return_value=1e14):
            with self.assertRaises(ValueError):
                self.payload(gate)
        gate=self.begin("preview")
        slot=desk.handle(self.store,{**gate,'reserve':True})
        path=Path(slot['stage'])
        path.write_bytes(RAW)
        with self.assertRaises(ValueError):
            desk.handle(self.store,{**gate,"size":len(RAW)+1})
        self.assertFalse(path.exists())

    def test_no_redirect_on_rate_limit_and_no_opt_in_for_old_clients(self):
        with self.assertRaises(online.VerificationRequired):
            self.begin(interactive=False)
        with patch.object(online.ApprovedFetch,"__call__",side_effect=online.ProviderBusy("4")):
            with self.assertRaises(online.ProviderBusy):
                desk.handle(self.store,dict(action="online",source="pubchem",query="CID 24261",
                                            confirm=True,interactive=True))

    def webfile(self,name,data,source='ccdc',host='www.ccdc.cam.ac.uk'):
        slot=desk.handle(self.store,dict(action='website',source=source,host=host,name=name,confirm=True))
        path=Path(slot['stage'])
        path.write_bytes(data)
        try:
            return desk.handle(self.store,dict(action='resume',operation='website',source=source,
                                               ticket=slot['ticket'],size=len(data),confirm=True))
        finally:
            self.assertFalse(path.exists())

    def test_website_cif_csv_ris_preview_save_and_forget(self):
        from server import export_prompt
        cif=b"""data_internal
_cell_length_a 4
_cell_length_b 5
_cell_length_c 6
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
Si1 Si 0.1 0.2 0.3
"""
        csv="id,value\n样品,-0.54\n".encode()
        ris=b"TY  - JOUR\nTI  - Synthetic\nAU  - A\nDO  - 10.1234/example\nER  - \n"
        for name,data in (("cell.cif",cif),("points.csv",csv),("sample.ris",ris)):
            row=self.webfile(name,data)
            self.assertEqual(row["choices"][0]["sha256"],sha256(data).hexdigest())
            self.assertTrue(row["website"])
            if name.endswith(".cif"):
                self.assertEqual(list(row['details']['cell']),[4,5,6,90,90,90])
                self.assertEqual(row['details']['asymmetricSites'],1)
            if name.endswith(".csv"):
                self.assertEqual(row['details']['fields']["列数"],"2")
            if name.endswith(".ris"):
                self.assertEqual(row['details']['fields']["题名"],"Synthetic")
            req=dict(action='save',source='ccdc',handle=row['handle'],id=row['id'],
                     format=row['format'],sha256=sha256(data).hexdigest())
            self.assertIsNotNone(export_prompt.plan_for('POST','/api/desktop/references',req))
            self.assertFalse((self.root/name).exists())
            with destination(self.root/name):
                desk.handle(self.store,req)
            self.assertEqual((self.root/name).read_bytes(),data)
            desk.handle(self.store,dict(action='website',source='ccdc',handle=row['handle'],discard=True))
            with self.assertRaisesRegex(ValueError,'预览已过期'):
                desk.handle(self.store,req)

    def test_portal_requires_official_origin_permission_and_valid_export(self):
        req=dict(action='website',source='icsd',host='icsd.fiz-karlsruhe.de',name='a.cif',confirm=True)
        for change in (dict(confirm=False),dict(host='example.org'),dict(source='icdd'),
                       dict(name='../../foo.csv'),dict(name='NUL.ris'),dict(name='x.cmd')):
            with self.assertRaises(ValueError):
                desk.handle(self.store,{**req,**change})
        for name,data in (('x.cif',b'<html>verify</html>'),('x.ris',b'TY  - JOUR\nTI  - No ending'),
                          ('x.csv',b'a,b\n1,=cmd\n'),('x.csv',b'a,b\nx,y,z'),
                          ('x.csv',b'header,body\none,<script>alert(2)</script>')):
            with self.assertRaises(ValueError):
                self.webfile(name,data)
        self.assertEqual(list(self.root.iterdir()),[])

    def test_source_groups_match_the_windows_portal(self):
        from workbench.reference_directory523 import ACCESS, DIRECTORY
        bridge=(Path(__file__).resolve().parents[1]/'flutter_ui/windows/runner/rruff_browser.cpp').read_text('utf-8')
        for source in ACCESS:
            line=next(x for x in bridge.splitlines() if 'key=="'+source+'"' in x)
            self.assertEqual(set(line.split('"')[3].split()),set(DIRECTORY[source]['hosts']))
