"""Offline, synthetic response contracts for the public crystal reference desk."""
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import structurelib
from workbench import reference_structures523 as ref


def wire(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2).encode()


def record(ident="mp-91", **attrs):
    # Right-handed skew cell. f=(0.25,0.5,0.75) -> x=(1.375,1.875,3).
    data = dict(chemical_formula_reduced="NaSi", chemical_formula_hill="NaSi",
                elements=["Na", "Si"], elements_ratios=[0.5, 0.5], nelements=2,
                dimension_types=[1, 1, 1], nperiodic_dimensions=3, structure_features=[],
                lattice_vectors=[[2, 0, 0], [1, 3, 0], [0.5, 0.5, 4]],
                nsites=2, species_at_sites=["A", "B"],
                species=[dict(name="A", chemical_symbols=["Na"], concentration=[1.0]),
                         dict(name="B", chemical_symbols=["Si"], concentration=[1.0])],
                cartesian_site_positions=[[0, 0, 0], [1.375, 1.875, 3]])
    data.update(attrs)
    return dict(type="structures", id=ident, attributes=data,
                links={"self": "https://invalid.example/untrusted"})


def packed(**attrs):
    return wire(dict(data=record(**attrs)))


MP = ("materials_project", "mp-91")
OPTIMADE = {
    "optimade": ("www.crystallography.net/cod/optimade", "9000123"),
    "materials_project": ("optimade.materialsproject.org", "mp-91"),
    "nomad": ("nomad-lab.eu/optimade/app/calculations", "-example_ID"),
    "oqmd": ("oqmd.org/optimade", "123456"),
    "aflow": ("aflow.org/API/optimade", "aflow:24cb6cf424319d07"),
}


class ReferenceStructureTests(TestCase):
    def setUp(self):
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("no DNS")))
        self.enterContext(patch("socket.create_connection", side_effect=AssertionError("no connection")))

    def test_direct_sources_and_exact_query_controls(self):
        self.assertEqual(set(ref.HOSTS), {"cod", *OPTIMADE})
        for key, (host, ident) in OPTIMADE.items():
            with self.subTest(source=key):
                item = record(ident)
                fetch = Mock(return_value=wire(dict(data=[item, item], links={"next": "not-used"})))
                rows = ref.search(key, "Na₂Si₂", 9, fetch)
                fetch.assert_called_once()
                address = urlsplit(fetch.call_args.args[0])
                self.assertEqual(f"{address.netloc}{address.path}", host + "/v1/structures")
                self.assertEqual(address.scheme, "https")
                self.assertEqual(ref.HOSTS[key], (address.hostname,))
                params = parse_qs(address.query)
                self.assertEqual(params["filter"], ['chemical_formula_reduced="NaSi"'])
                self.assertEqual(params["page_limit"], ["9"])
                self.assertIn("nsites", params["response_fields"][0])
                self.assertEqual(len(rows), 1)
                entry = rows[0]
                self.assertEqual(set(entry), {"id", "title", "summary", "url", "fields", "format"})
                self.assertEqual((entry["id"], entry["format"]), (ident, "json"))
                self.assertEqual(entry["url"], "https://" + host + "/v1/structures/" + ident.replace(":", "%3A"))
                self.assertNotIn("invalid.example", str(entry))
                self.assertTrue(all(isinstance(v, str) for v in entry["fields"].values()))
                original = wire(dict(data=item))
                fetch = Mock(return_value=original)
                self.assertEqual(ref.search(key, "id:" + ident, 1, fetch), rows)
                self.assertEqual(ref.acquire(key, ident, fetch), (original, "json"))
                self.assertEqual([c.args for c in fetch.call_args_list], [(entry["url"],)] * 2)

    def test_known_formulas_and_cod_names(self):
        for key, term, field, expected in (
                ("cod", "SiO₂", "formula", "O2 Si"),
                ("cod", "NaHCO3", "formula", "C H Na O3"),
                ("cod", "Ca3(Al2Si3O12)", "formula", "Al2 Ca3 O12 Si3"),
                ("cod", "Ca(OH)2", "formula", "Ca H2 O2"),
                ("cod", "Hydrous low cordierite", "text", "Hydrous low cordierite"),
                ("cod", "石英", "text", "石英"),
                ("cod", "9000123", "id", "9000123"),
                ("optimade", "Fe2(SO4)3", "filter", 'chemical_formula_reduced="Fe2O12S3"'),
                ("oqmd", "Si₂O₄", "filter", 'chemical_formula_reduced="O2Si"')):
            with self.subTest(source=key, term=term):
                call = Mock(return_value=wire({"data": []}))
                self.assertEqual(ref.search(key, term, 5, call), [])
                query = urlsplit(call.call_args.args[0])
                self.assertEqual(parse_qs(query.query)[field], [expected])
                if key == "cod":
                    self.assertEqual(query.path, "/cod/result")
                    self.assertEqual(parse_qs(query.query)["format"], ["json"])

    def test_cod_metadata_dedup_before_limit_no_urls_from_result(self):
        payload = [
            {"file": "https://invalid.example/9999999.cif"},
            {"file": "../9000123.cif"},
            {"file": "9000123.cif", "mineral": "石英", "formula": "O2 Si", "sg": "P 31 2 1",
             "url": "https://invalid.example/override"},
            {"file": "9000123.cif"},
            {"codid": 9000124, "title": "next"},
            {"file": "9000125.cif"},
        ]
        for wrapper in [payload, {"data": payload}, {"results": payload}, {"records": payload}]:
            items = ref.search("cod", "Quartz", 2, lambda u: wire(wrapper))
            self.assertEqual([x["id"] for x in items], ["9000123", "9000124"])
            self.assertEqual(items[0]["url"], "https://www.crystallography.net/cod/9000123.html")
            self.assertEqual(items[0]["format"], "cif")
            self.assertEqual(items[0]["title"], "石英")
            self.assertEqual(items[0]["fields"]["空间群"], "P 31 2 1")
            self.assertNotIn("invalid.example", str(items))
        self.assertEqual(ref.search("cod", "9000124", 30, lambda u: wire(payload)), [items[1]])

    def test_formula_search_requires_verifiable_composition_and_keeps_valid_rows(self):
        for source, (_, ident) in OPTIMADE.items():
            wrong = record(ident, chemical_formula_reduced=None, chemical_formula_descriptive="CaCO3")
            wrong["attributes"].pop("chemical_formula_hill")
            good = record(ident, chemical_formula_reduced=None, chemical_formula_descriptive="Si₂O₄")
            good["attributes"].pop("chemical_formula_hill")
            with self.subTest(source=source):
                hits = ref.search(source, "SiO2", 3, lambda _: wire(dict(data=[wrong, good])))
                self.assertEqual([x["id"] for x in hits], [ident])
                self.assertEqual(hits[0]["fields"]["最简化学式"], "O2Si")
                self.assertEqual(hits[0]["title"], "Si₂O₄")
                for broken in (wrong, record(ident, chemical_formula_reduced="NaSi"),
                               record(ident, chemical_formula_reduced="O2Si", chemical_formula_hill=None,
                                      chemical_formula_descriptive="CaCO3"),
                               dict(id=ident, type="structures", attributes={"nsites": 3}),
                               dict(id=ident, type="structures", attributes={"chemical_formula_reduced": 1}),
                               record("not/an/id"), "invalid"):
                    with self.assertRaises(ValueError):
                        ref.search(source, "SiO2", 3, lambda _: wire(dict(data=[broken])))
                self.assertEqual(ref.search(source, "SiO2", 3, lambda _: wire(dict(data=[]))), [])

    def test_cod_keeps_text_synonyms_but_rejects_wholly_invalid_rows(self):
        for name in ("Rock crystal", "石英", "SiO₂"):
            entry = {"file": "9000123.cif", "mineral": "Quartz", "formula": "Si2 O4"}
            rows = ref.search("cod", name, 2, lambda _: wire([{}, entry]))
            self.assertEqual([r["title"] for r in rows], ["Quartz"])
            with self.assertRaises(ValueError):
                ref.search("cod", name, 2, lambda _: wire([None, {"file":"../9000123.cif"}]))
        with self.assertRaises(ValueError):
            ref.search("cod", "9000123", 1, lambda _: wire([{"file":"9000456.cif"}]))

    def test_cif_identity_full_readback_and_bad_bodies(self):
        original = (Path(__file__).resolve().parents[1] / "docs" / "示例工程" /
                    "科研制图" / "精修" / "Al.cif").read_bytes()
        raw = original.replace(b"data_Al", b"data_9000123\n_cod_database_code 9000123")
        fetch = Mock(return_value=raw)
        self.assertEqual(ref.acquire("cod", "9000123", fetch), (raw, "cif"))
        fetch.assert_called_once_with("https://www.crystallography.net/cod/9000123.cif")
        for wrong in (original, b"<html>unknown</html>", raw.replace(b"9000123", b"9000124", 1),
                      raw.replace(b"code 9000123", b"code 9000124"), raw + b"\n" + raw,
                      raw.replace(b"0 0 0 1", b"0 0 0 2"), raw.replace(b"4.0495", b"-0.01"),
                      raw.replace(b"0 0 0 1", b"0 0 ? 1"), raw + b"\nAl2 Al 0 0 0",
                      raw.replace(b"data_9000123", b"# data block removed")):
            self.assertNotEqual(raw, wrong)
            with self.assertRaises(ValueError):
                ref.acquire("cod", "9000123", lambda u: wrong)

    def test_online_cif_rejects_conflicts_before_legacy_expansion(self):
        cell = ("data_9000123\n_cell_length_a 5\n_cell_length_b 6\n_cell_length_c 7\n"
                "_cell_angle_alpha 90\n_cell_angle_beta 90\n_cell_angle_gamma 90\n"
                "_space_group_IT_number 1\n")
        sites = ("loop_\n_atom_site_label\n_atom_site_fract_x\n_atom_site_fract_y\n"
                 "_atom_site_fract_z\nSi1 .25 .5 .75\n")
        # Equivalent old and new IT tags are common in exchanged records.
        same = cell + "_symmetry_Int_Tables_number 1.0\n" + sites
        ref.checked_cif(same.encode(), cod_id="9000123")
        valid_text = ("_audit_creation_method\n;test's line\nsecond line\n;\n"
                      "_chemical_name_common 'synthetic test' # comment with 'quotes\n")
        ref.checked_cif((cell + valid_text + sites).encode())
        extra = ["_symmetry_Int_Tables_number 225\n", "_space_group_IT_number 225\n",
                 "_cell_length_a 12\n", "_symmetry_Int_Tables_number 2.1\n",
                 "_space_group_symop_operation_xyz 'x,y,z'\n_symmetry_Int_Tables_number 999\n"]
        with patch.object(structurelib, "parse_cif", side_effect=AssertionError("must reject first")):
            for text in [cell + item + sites for item in extra] + [
                    cell + sites.replace("_atom_site_fract_z", "_atom_site_fract_y"),
                    cell + sites + "_audit_creation_method 'unterminated",
                    cell + sites + "_audit_creation_method\n;unterminated\n"]:
                with self.subTest(tail=text[-72:]), self.assertRaises(ValueError):
                    ref.checked_cif(text.encode())

    def test_bound_expansion_counts_both_operation_columns_and_implicit_groups(self):
        cell = ("data_test\n_cell_length_a 5\n_cell_length_b 6\n_cell_length_c 7\n"
                "_cell_angle_alpha 90\n_cell_angle_beta 90\n_cell_angle_gamma 90\n")
        sites = ("loop_\n_atom_site_label\n_atom_site_fract_x\n_atom_site_fract_y\n"
                 "_atom_site_fract_z\n" + "Si1 .25 .5 .75\n" * 1501)
        both = ("loop_\n_space_group_symop_operation_xyz\n_symmetry_equiv_pos_as_xyz\n"
                "'x,y,z' '-x,-y,-z'\n")
        group = "_space_group_IT_number 2\n"
        with patch.object(structurelib, "parse_cif", side_effect=AssertionError("must reject first")):
            for tags in (both, group, group + "_space_group_symop_operation_xyz ''\n"):
                with self.subTest(tags=tags), self.assertRaises(ValueError):
                    ref.checked_cif((cell + tags + sites).encode())

    def test_invalid_queries_do_not_fetch_or_follow_urls(self):
        fetch = Mock(side_effect=AssertionError("must reject before fetch"))
        for source in ref.HOSTS:
            for ident in ("../1000000", "file.cif", "https://example.test/123", "C:\\X", " ",
                          "123#", "A%2Fb", "A?x=y", "123\n", "0" * 150, "a/b", None):
                with self.assertRaises(ValueError):
                    ref.acquire(source, ident, fetch)
            for term in ("", "id:../X", "file://bad", "x\nid", "id:https://example.test",
                         "C:\\a.cif", "x" * 170):
                with self.assertRaises(ValueError):
                    ref.search(source, term, 2, fetch)
        for source in ("amcsd", "unknown", None):
            with self.assertRaises(ValueError):
                ref.search(source, "SiO2", 1, fetch)
        for term in ("silica", "Fe(OH", "Ca0O", "Na3.2O", "R2D2", 'Fe" OR id="mp-1'):
            with self.assertRaises(ValueError):
                ref.search("nomad", term, 1, fetch)
        for limit in (False, 2.5, 101, -1, 0):
            with self.assertRaises(ValueError):
                ref.search("cod", "Quartz", limit, fetch)
        fetch.assert_not_called()

    def test_json_errors_wrong_record_no_silent_fallback(self):
        for invalid in (b"", b"[" * 1200, b"null", b"\xff", b"<html>", b" " * (4 * 1024 * 1024 + 1),
                        b'{"data":{},"data":{}}', b'{"data":NaN}', b'{"data":1e9999}',
                        wire({"errors": [{"title": "invalid"}], "data": record()}),
                        wire({"data": record("mp-92")}), wire({"data": [record()]}),
                        wire({"data": dict(record(), type="references")})):
            with self.assertRaises(ValueError):
                ref.acquire(*MP, lambda u: invalid)
        response = [record("https://invalid.example"), record("mp-2", nperiodic_dimensions=2), record()]
        entries = ref.search("materials_project", "NaSi", 15, lambda u: wire({"data": response}))
        self.assertEqual([(x["id"], x["format"]) for x in entries], [("mp-2", ""), ("mp-91", "json")])

    def test_nonorthogonal_cell_and_positions_from_either_coordinate_system(self):
        coords = [[0, 0, 0], [0.25, 0.5, 0.75]]
        for raw in (packed(), packed(fractional_site_positions=coords),
                    packed(cartesian_site_positions=None, fractional_site_positions=coords)):
            result = ref.describe(*MP, raw)
            self.assertEqual(result["cell_volume"], 24)
            angles = [math.degrees(math.acos(v)) for v in
                      [2 / math.sqrt(165), 1 / math.sqrt(66), 1 / math.sqrt(10)]]
            for actual, ref_value in zip(result["cell"], [2, math.sqrt(10), math.sqrt(16.5), *angles]):
                self.assertAlmostEqual(actual, ref_value, places=9)
            self.assertEqual(result["sites"][1]["frac"], coords[1])
            self.assertEqual(result["sites"][1]["cart"], [1.375, 1.875, 3])
            self.assertEqual(result["sites"][1]["element"], "Si")
            self.assertEqual(result["warnings"], [])
            self.assertEqual(result["formula"], "NaSi")
            self.assertEqual(ref.acquire(*MP, lambda u: raw), (raw, "json"))

    def test_occupancy_vacancy_mixture_and_correlated_assemblies(self):
        raw = packed(
            species=[dict(name="A", chemical_symbols=["Na", "K", "vacancy"], concentration=[0.2, 0.5, 0.3]),
                     dict(name="B", chemical_symbols=["X"], concentration=[1.0])],
            structure_features=["assemblies", "disorder", "implicit_atoms"],
            assemblies=[dict(sites_in_groups=[[0], [1]], group_probabilities=[0.75, 0.25])])
        info = ref.describe(*MP, raw)
        first, second = info["sites"]
        self.assertEqual(first["element"], "")
        self.assertEqual(first["components"][2], {"element": "vacancy", "occupancy": 0.3})
        self.assertAlmostEqual(first["occupancy"], 0.525)
        self.assertEqual(second["occupancy"], 0.25)
        self.assertEqual(second["element"], "X")
        self.assertEqual((second["assembly"], second["group"]), (0, 1))
        for caution in ("混合占位", "空位", "无序", "X", "未定位"):
            self.assertIn(caution, str(info["warnings"]))
        self.assertEqual(ref.acquire(*MP, lambda u: raw), (raw, "json"))
        with self.assertRaises(ValueError):
            ref.derived_cif(*MP, raw)

    def test_incomplete_or_inconsistent_structure_rejected(self):
        defaults = record()["attributes"]
        for issue in [dict(nsites=True), dict(nsites=3001), dict(nsites=1),
                      dict(dimension_types=[0, 1, 1]), dict(nperiodic_dimensions=2),
                      dict(lattice_vectors=None), dict(lattice_vectors=[[1, 1, 1]] * 3),
                      dict(species_at_sites=["A"]), dict(species_at_sites=["A", "missing"]),
                      dict(species=[]), dict(species=[defaults["species"][0]] * 2),
                      dict(cartesian_site_positions=None), dict(cartesian_site_positions=[[0, 0, 0]]),
                      dict(cartesian_site_positions=[[0, 0, 0], [1, False, 3]]),
                      dict(fractional_site_positions=[[0, 0, 0], [0.2, 0.5, 0.75]]),
                      dict(structure_features=["assemblies"]),
                      dict(assemblies=[dict(sites_in_groups=[[0], [2]], group_probabilities=[.5, .5])]),
                      dict(assemblies=[dict(sites_in_groups=[[0], [0]], group_probabilities=[.5, .5])])]:
            with self.subTest(fields=issue), self.assertRaises(ValueError):
                ref.describe(*MP, packed(**issue))
        for symbols, fractions in ((["Na", "K"], [.5]), (["Na"], []), (["Na"], [True]),
                                   (["Na"], [.65]), (["Na", "K"], [1.1, -.1]), (["Zz"], [1])):
            items = deepcopy(defaults["species"])
            items[0].update(chemical_symbols=symbols, concentration=fractions)
            with self.assertRaises(ValueError):
                ref.describe(*MP, packed(species=items))

    def test_derived_coordinates_provenance_and_no_untrusted_labels(self):
        for span in (None, "unit_cell", "molecular_unit_cell"):
            species = record()["attributes"]["species"]
            species[0]["name"] = "_atom_site_label ' untrusted"
            raw = packed(species=species, site_coordinate_span=span,
                         species_at_sites=[species[0]["name"], "B"],
                         space_group_it_number=14, chemical_formula_descriptive="foreign\nloop_")
            text = ref.derived_cif(*MP, raw).decode("ascii")
            self.assertIn("Derived from OPTIMADE", text)
            self.assertIn("not the original", text)
            self.assertIn(sha256(raw).hexdigest(), text)
            self.assertIn(MP[0], text)
            self.assertIn(MP[1], text)
            self.assertNotIn("untrusted", text)
            self.assertNotIn("foreign", text)
            st = structurelib.parse_cif(text)
            self.assertEqual(st["it_number"], 1)
            self.assertEqual(st["sg_name"], "P 1")
            self.assertEqual(len(st["ops"]), 1)
            self.assertAlmostEqual(structurelib.cell_volume(st["cell"]), 24, places=10)
            self.assertEqual([(r["element"], r["fx"], r["fy"], r["fz"], r["occ"]) for r in st["sites"]],
                             [("Na", 0, 0, 0, 1), ("Si", .25, .5, .75, 1)])
            self.assertEqual([r["element"] for r in structurelib.expand(st)], ["Na", "Si"])

    def test_json_only_when_full_cell_or_composition_not_proven(self):
        for issue in (dict(site_coordinate_span="asymmetric_unit"), dict(structure_features=None),
                      dict(dimension_types=None, nperiodic_dimensions=None),
                      dict(structure_features=["implicit_atoms"]),
                      dict(structure_features=["disorder"]), dict(elements=["Na", "C"]),
                      dict(elements_ratios=[0.1, 0.9]), dict(nelements=1),
                      dict(chemical_formula_reduced="Na2Si"), dict(chemical_formula_hill="NaCl"),
                      dict(lattice_vectors=[[2, 0, 0], [1, 3, 0], [0.5, 0.5, -4]]),
                      dict(cartesian_site_positions=[[0, 0, 0], [0, 0, 0]]),
                      dict(cartesian_site_positions=[[0, 0, 0], [1, 3, 0]]),
                      dict(cartesian_site_positions=None,
                           fractional_site_positions=[[0.0005, 0, 0], [1.0005, 0, 0]])):
            with self.subTest(fields=issue):
                raw = packed(**issue)
                self.assertEqual(ref.acquire(*MP, lambda u: raw), (raw, "json"))
                with self.assertRaises(ValueError):
                    ref.derived_cif(*MP, raw)
        with self.assertRaises(ValueError):
            ref.derived_cif("materials_project", "unsafe\nloop_", packed())

    def test_against_numpy_for_128_skew_cells(self):
        import numpy as np
        rng = np.random.default_rng(523)
        for _ in range(128):
            lattice = rng.normal(size=(3, 3)) + np.diag(rng.uniform(3, 11, 3))
            while np.linalg.det(lattice) < 1:
                lattice += np.eye(3)
            # Include negative coordinates and sites in translated images.
            cart = rng.uniform(-.6, 1.1, (7, 3)) @ lattice
            attrs = dict(species=[dict(name="Si", chemical_symbols=["Si"], concentration=[1])],
                         nsites=7, nperiodic_dimensions=3, structure_features=[], species_at_sites=["Si"] * 7,
                         lattice_vectors=lattice.tolist(), cartesian_site_positions=cart.tolist())
            raw = wire(dict(data=dict(id=MP[1], type="structures", attributes=attrs)))
            decoded = structurelib.parse_cif(ref.derived_cif(*MP, raw).decode())
            actual = np.asarray([[atom[d] for d in ("fx", "fy", "fz")] for atom in decoded["sites"]])
            lengths = np.linalg.norm(lattice, axis=1)
            angles = [math.degrees(math.acos(np.dot(lattice[a], lattice[b]) / (lengths[a] * lengths[b])))
                      for a, b in [(1, 2), (2, 0), (0, 1)]]
            self.assertLess(np.max(np.abs(np.linalg.solve(lattice.T, cart.T).T - actual)), 1e-10)
            self.assertLess(np.max(np.abs(decoded["cell"][3:] - np.asarray(angles))), 1e-9)
            self.assertLess(abs(ref.describe(*MP, raw)["cell_volume"] - np.linalg.det(lattice)), 1e-9)

    def test_derived_structure_is_rejected_if_native_readback_changes(self):
        parser = structurelib.parse_cif
        for prop, wrong in (("element", "K"), ("fx", 0.1), ("occ", 0.2)):
            def broken(text):
                parsed = parser(text)
                parsed["sites"][0][prop] = wrong
                return parsed

            with patch.object(structurelib, "parse_cif", side_effect=broken), self.assertRaises(ValueError):
                ref.derived_cif(*MP, packed())

    def test_reference_desk_confirms_request_and_binds_both_downloads(self):
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from workbench import reference_desk523 as desk, reference_online523 as online

        folder = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent)))
        store = SimpleNamespace(path=folder / "library.sqlite3")
        original = packed()
        secondary = packed(structure_features=["disorder"])
        listing = wire({"data": [record(), record("mp-2", chemical_formula_reduced="Al")]})
        fetch = Mock(side_effect=[listing, original, secondary])
        self.enterContext(patch.dict(desk._CACHE, clear=True))
        self.enterContext(patch.object(online, "ApprovedFetch", return_value=fetch))
        self.enterContext(patch.object(desk, "_write", return_value={"path": "chosen"}))
        query = dict(action="online", source=MP[0], query="NaSi")
        preview = dict(action="preview", source=MP[0], id=MP[1])
        for body in (query, preview):
            with self.assertRaises(ValueError):
                desk.handle(store, body)
        fetch.assert_not_called()
        first, = desk.handle(store, dict(query, confirm=True))["items"]
        self.assertEqual(first["id"], MP[1])
        self.assertEqual(first["url"], "https://optimade.materialsproject.org/v1/structures/mp-91")
        data = desk.handle(store, dict(preview, confirm=True))
        self.assertEqual(data["details"]["nsites"], 2)
        self.assertEqual(data["details"]["sites"][1]["frac"], [0.25, 0.5, 0.75])
        options = {item["format"]: item for item in data["choices"]}
        self.assertEqual(set(options), {"json", "cif"})
        for fmt, content in (("json", original), ("cif", ref.derived_cif(*MP, original))):
            self.assertEqual(options[fmt]["derived"], fmt == "cif")
            digest = sha256(content).hexdigest()
            self.assertEqual(options[fmt]["sha256"], digest)
            save = dict(preview, action="save", handle=data["handle"], format=fmt, sha256=digest)
            with self.assertRaises(ValueError):
                desk.handle(store, dict(save, sha256="0" * 64))
            desk.handle(store, save)
            self.assertEqual(desk._write.call_args.args[1], content)
        blocked = desk.handle(store, dict(preview, confirm=True, refresh=True))
        self.assertEqual([c["format"] for c in blocked["choices"]], ["json"])
        self.assertIn("limitation", blocked["details"])
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual(list(folder.iterdir()), [])
