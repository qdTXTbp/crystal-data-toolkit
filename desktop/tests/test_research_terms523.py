"""Localized field captions must track the live method registry."""
from pathlib import Path
import json
import re
import unittest

from workbench.research import METHODS

ROOT = Path(__file__).resolve().parents[1] / "flutter_ui" / "lib" / "ui"


class Terms(unittest.TestCase):
    def test_all_user_facing_fields_have_captions(self):
        text = (ROOT / "research_terms_en.dart").read_text(encoding="utf8")
        captions = json.loads("{" + text.split("String>{", 1)[1].split("};", 1)[0].strip().rstrip(",") + "}")
        required = set()
        for spec in METHODS.values():
            terms = [spec.hint]
            for field in spec.fields:
                terms += [field.get(k) for k in ("title", "group", "help")]
                for name in ("choices", "slots"):
                    terms.extend(field.get(name, {}).values())
            required.update(s for s in terms if s and re.search("[一-鿿]", s))
        self.assertFalse(required - captions.keys(), sorted(required - captions.keys()))
        for zh, en in captions.items():
            self.assertTrue(en.strip() and not re.search("[一-鿿]", en), zh)
            for token in ("Å", "μm", "°", "⁻¹", "₁₇₆", "₂₃₅", "₂₃₈", "1σ", "2σ", "P4/mbm", "X₃⁺", "ρ", "⁷", "⁸"):
                if token in zh:
                    self.assertIn(token, en, zh)

    def test_picker_and_dialog_have_the_same_methods(self):
        text = (ROOT / "research_labels.dart").read_text(encoding="utf8")
        for label in ("researchLabels", "researchLabelsEn"):
            labels = text.split("const "+label+" =", 1)[1].split("};", 1)[0]
            self.assertEqual(set(re.findall(r"'(\w+)' *:", labels)), set(METHODS))
