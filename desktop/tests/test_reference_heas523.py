"""HEAS API-shaped fixtures and offline tests. No records from a live database."""
import json
from unittest import TestCase
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

from workbench import reference_heas523 as heas, reference_online523 as online

CASES = json.loads(r'''[
{"db":"mp","reply":{"success":true,"data":[{"mp_id":"mp-700101","formula":"SiO2"}]},"ok":true},
{"db":"mp","reply":{"success":true,"data":[]},"ok":true},
{"db":"alex","reply":{"success":true,"data":[{"mp_id":"agm007","formula":"TiO2","type":"alex"}]},"ok":true},
{"db":"mp","reply":{"success":true,"data":[{"mp_id":"mp-700104","formula":"CuO"},{"mp_id":"mp-700104","formula":"CuO"}]},"ok":true},
{"db":"mp","reply":{"success":true,"data":[{"mp_id":"mp-987654321098765","formula":"ZrO2","type":"mp"}]},"ok":true},
{"db":"alex","reply":{"success":true,"data":[{"mp_id":"agm0","formula":"CaO"},{"mp_id":"agm012345678901234","formula":"MgO"}]},"ok":true},
{"db":"mp","reply":{"success":true,"data":[{"mp_id":"mp-700201","formula":"SiO2"},{"mp_id":"agm924","formula":"NaCl"}]},"ok":false},
{"db":"mp","reply":{"success":"true","data":[{"mp_id":"mp-700202","formula":"KCl"}]},"ok":false},
{"db":"alex","reply":{"success":true,"data":[{"mp_id":"agm352"}]},"ok":false},
{"db":"alex","reply":{"success":true,"data":[{"mp_id":"agm１２３","formula":"ZnO"}]},"ok":false},
{"db":"mp","reply":{"success":true,"data":[{"mp_id":"mp-700205","formula":"SiO2\nmp-999"}]},"ok":false},
{"db":"mp","reply":{"success":true,"data":[{"mp_id":"mp-700206","formula":"SiO2"},{"mp_id":"mp-0907","formula":"FeO"}]},"ok":false},
{"db":"mp","reply":{"success":true,"data":[{"mp_id":"mp-700208","formula":""}]},"ok":false},
{"db":"alex","reply":{"success":true,"data":[{"mp_id":"agm909","formula":"1234567890A1234567890A1234567890A1234567890A1234567890A1234567890A1234567890A1234567890A1234567890A1234567890A1234567890A"}]},"ok":false},
{"db":"mp","reply":{"success":true,"data":[{"mp_id":"mp-700210","formula":"Fe\tO"}]},"ok":false},
{"db":"alex","reply":{"success":true,"data":{"mp_id":"agm911","formula":"PbO"}},"ok":false}
]''')
CELL = """data_Demo
_cell_length_a 5
_cell_length_b 6
_cell_length_c 7
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_space_group_IT_number 1
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
Si1 Si 0.25 0.5 0.75
"""


def success(data):
    return json.dumps({"success": True, "data": data}).encode()


class DomesticMaterials(TestCase):
    def test_six_valid_and_ten_invalid_api_responses(self):
        self.assertEqual((len(CASES), sum(x["ok"] for x in CASES)), (16, 6))
        for example in CASES:
            with self.subTest(example=example):
                db, reply = example["db"], example["reply"]
                if example["ok"]:
                    rows = heas._rows(db, reply)
                    self.assertEqual([r["id"] for r in rows], list(dict.fromkeys(
                        item["mp_id"] for item in reply["data"])))
                else:
                    with self.assertRaises(ValueError):
                        heas._rows(db, reply)

    def test_computed_models_have_source_and_units_of_access(self):
        for db, query, ident, title in [("mp","SiO2","mp-103","Materials Project"),
                                        ("alex","alex:SiO2","agm000123","Alexandria")]:
            fetch = Mock(return_value=success([dict(mp_id=ident, formula="SiO2")]))
            row, = online.search("heas", query, 6, fetch)
            self.assertEqual((row["format"],row["source"],row["id"]),("cif","heas",ident))
            self.assertEqual((row["fields"]["原数据库"], row["fields"]["结构类型"]),(title,"计算结构"))
            self.assertIn(title, row["summary"])
            url = urlsplit(fetch.call_args.args[0])
            self.assertEqual((url.scheme,url.netloc,url.path),("https","heas.labs.gt.ac.cn","/api/v1/search"))
            self.assertEqual(parse_qs(url.query), {"db":[db],"q":["SiO2"],"limit":["6"]})
            fetch.assert_called_once()

    def test_silver_compounds_are_not_alexandria_ids(self):
        for term in ("AgMnO2", "AgMoO4", "mp:AgMnO2", "alex:AgMgO2"):
            fetch = Mock(return_value=success([]))
            online.search("heas",term,5,fetch)
            params = parse_qs(urlsplit(fetch.call_args.args[0]).query)
            self.assertEqual(params["q"],[term.split(":")[-1]])
            self.assertEqual(params["db"],["alex" if term.startswith("alex:") else "mp"])

    def test_subscript_formula_queries_leave_material_identifiers_strict(self):
        for query, db, ident in [("SiO₂","mp","mp-100"), ("mp:SiO₂","mp","mp-101"),
                                 ("alex:SiO₂","alex","agm001")]:
            fetch = Mock(return_value=success([dict(mp_id=ident, formula="SiO2")]))
            row, = online.search("heas", query, 4, fetch)
            params = parse_qs(urlsplit(fetch.call_args.args[0]).query)
            self.assertEqual((params["q"],params["db"]), (["SiO2"], [db]))
            self.assertIn("化学式相同", row["summary"])
        fetch = Mock(return_value=success([dict(mp_id="mp-41", formula="AgMnO₂")]))
        row, = online.search("heas", "AgMnO₂", 4, fetch)
        self.assertIn("化学式相同", row["summary"])
        self.assertIn("q=AgMnO2", fetch.call_args.args[0])
        for query in ("mp-₁₂₃", "agm₀₁", "alex:agm₁", "mp:mp-₂"):
            fetch = Mock()
            with self.subTest(query=query), self.assertRaises(ValueError):
                online.search("heas", query, 4, fetch)
            fetch.assert_not_called()

    def test_ambiguous_json_fields_and_nonfinite_numbers_are_rejected(self):
        replies = [
            b'{"success":false,"success":true,"data":[]}',
            b'{"success":true,"data":[{"mp_id":"mp-1","mp_id":"mp-2","formula":"SiO2"}]}',
            b'{"success":true,"data":[{"mp_id":"mp-1","formula":"SiO2","value":NaN}]}',
            b'{"success":true,"data":[],"score":1e9999}',
        ]
        for raw in replies:
            with self.subTest(body=raw), self.assertRaises(ValueError):
                online.search("heas","SiO2",4,Mock(return_value=raw))
        detail = b'{"success":true,"data":{"mp_id":"mp-2","mp_id":"mp-1","summary":{"formula":"Si"}}}'
        with self.assertRaises(ValueError):
            online.search("heas","mp-1",4,Mock(return_value=detail))
        envelope = success(dict(mp_id="mp-1",cif_content=CELL))
        for field in (b'"cif_content": "contradiction", ', b'"mp_id":"mp-2", '):
            raw = envelope.replace(b'"mp_id":', field + b'"mp_id":')
            with self.assertRaises(ValueError):
                online.acquire("heas","mp-1",Mock(return_value=raw))

    def test_exact_formula_first_but_related_hits_retain_their_identity(self):
        for term, forms in [("SiO2", ["La2CoSiO2", "SiO2", "SiO2", "CaSiO2"]),
                            ("Co", ["CO", "Co", "Co", "CoO"])]:
            rows = online.search("heas", term, 4, Mock(return_value=success(
                [dict(mp_id="mp-"+str(n), formula=f) for n,f in enumerate(forms,1)])))
            self.assertEqual([r["id"] for r in rows], ["mp-2","mp-3","mp-1","mp-4"])
            self.assertIn("化学式相同", rows[0]["summary"])
            self.assertIn("相关结果", rows[2]["summary"])

    def test_exact_id_uses_detail_contract_and_checks_identity(self):
        for key, ident in (("mp_id","mp-314"),("mat_id","agm000114")):
            doc = {key:ident, "summary":{"formula":"Si"}}
            if key == "mat_id":
                doc["formula"] = "Si"
            fetch = Mock(return_value=success(doc))
            row, = online.search("heas", ident, 4, fetch)
            self.assertEqual(row["id"], ident)
            self.assertTrue(fetch.call_args.args[0].endswith("/materials/"+ident))
            fetch.return_value = success({**doc,key:ident+"2"})
            with self.assertRaises(ValueError):
                online.search("heas", ident, 4, fetch)
        for term in ("红宝石", "mp-01", "agm１２３","alex:mp-10", "Fe&db=mp", "mp:agm007", "../Si", "A"*121):
            fetch = Mock()
            with self.assertRaises(ValueError):
                online.search("heas", term, 4, fetch)
            fetch.assert_not_called()

    def test_cif_matches_envelope_and_has_one_complete_structural_block(self):
        for ident in ("mp-10001","agm005001"):
            text = ("# from " + ident + "\n") + CELL
            fetch = Mock(return_value=success(dict(mp_id=ident,cif_content=text)))
            raw, fmt = online.acquire("heas",ident,fetch)
            self.assertEqual((raw,fmt),(text.encode(),"cif"))
            self.assertTrue(fetch.call_args.args[0].endswith("/materials/"+ident+"/cif"))
            for bad_id,bad in [(ident+"3",text),(ident,"<html>forbidden</html>"),
                               (ident,text+CELL),(ident,text+"Si2 Si 0"),(ident,"data_bad"),
                               (ident,""), (ident, CELL.replace("0.5 0.75","0.5 ?"))]:
                fetch.return_value = success(dict(mp_id=bad_id,cif_content=bad))
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    online.acquire("heas",ident,fetch)
        fetch.return_value = success(dict(mp_id="agm3",cif_content="# from agm1\n"+CELL))
        with self.assertRaisesRegex(ValueError,"注释"):
            online.acquire("heas","agm3",fetch)

    def test_mismatched_formula_does_not_silently_collapse(self):
        data = [dict(mp_id="mp-31",formula=f) for f in ("SiO2","CO2")]
        with self.assertRaisesRegex(ValueError,"不同化学式"):
            online.search("heas","SiO2",1,Mock(return_value=success(data)))
