import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import contract
import workflow


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.doc = contract.template("Luma")
        self.doc.update(inputs="Blatt 1 bis 3", protected="Augenform")
        for task in self.doc["tasks"].values():
            task.update(state="accepted", reviewer="Prüfagent", finding="Sitz geprüft",
                        improvement="Abstand korrigiert", evidence="Nachmessung 0 mm")
        self.change = dict(task="modell", proposal="Vier Flügel", impact="Größere Spannweite",
                           alternative="Zwei behalten", decision="pending", reply="", applied=False)

    def test_pending_decision_stops_affected_work_and_render(self):
        self.doc["changes"].append(self.change)
        for key in ("modell", "material"):
            self.doc["tasks"][key]["state"] = "open"
        contract.validate(self.doc, before="material")
        with self.assertRaisesRegex(ValueError, "Nutzerentscheidung"):
            contract.validate(self.doc, before="modell")
        self.doc["tasks"]["modell"]["state"] = "accepted"
        self.doc["tasks"]["material"]["state"] = "accepted"
        with self.assertRaisesRegex(ValueError, "Nutzerentscheidung"):
            contract.validate(self.doc)

    def test_decision_is_specific_and_not_a_sharing_preference(self):
        self.doc["changes"].append(self.change)
        self.doc["enabled"] = True
        self.change.update(decision="approved", applied=True)
        with self.assertRaises(ValueError):
            contract.validate(self.doc)
        self.change.update(reply="Ja, vier Flügel.")
        contract.validate(self.doc)
        self.change.update(decision="rejected", reply="Zwei behalten.")
        with self.assertRaises(ValueError):
            contract.validate(self.doc)
        self.change.update(applied=False)
        contract.validate(self.doc)

    def test_no_missing_or_unreviewed_work(self):
        task = self.doc["tasks"]["modell"]
        for field in ("agent", "acceptance", "scope", "deliverable", "reviewer",
                      "finding", "improvement", "evidence", "state"):
            with self.subTest(field=field), patch.dict(task, {field: " "}):
                with self.assertRaises(ValueError):
                    contract.validate(self.doc)
        for state in ("rework", "open", "outside", "blocked"):
            with patch.dict(task, state=state), self.assertRaises(ValueError):
                contract.validate(self.doc)
        del self.doc["tasks"]["rig"]
        with self.assertRaises(ValueError):
            contract.validate(self.doc)

    def test_only_external_engine_blocker_can_remain_open(self):
        self.doc["tasks"]["unreal"]["state"] = "blocked"
        with contextlib.redirect_stderr(io.StringIO()) as err:
            contract.validate(self.doc)
        self.assertIn("Unreal ausstehend", err.getvalue())

    def test_bound_source_and_contract_must_both_match(self):
        with tempfile.TemporaryDirectory() as work:
            log = Path(work) / "figur.json"
            source = Path(work) / "figur.blend"
            log.write_text(json.dumps(self.doc), encoding="utf-8")
            source.write_bytes(b"v1")
            with self.assertRaises(ValueError):
                contract.check(log, source)
            contract.check(log, source, seal=True)
            contract.check(log, source)
            source.write_bytes(b"v2")
            with self.assertRaises(ValueError):
                contract.check(log, source)
            source.write_bytes(b"v1")
            log.write_text(json.dumps(dict(self.doc, character="andere")), encoding="utf-8")
            with self.assertRaises(ValueError):
                contract.check(log, source)

    def test_prompt_always_contains_contract_and_final_render(self):
        for args in ([], ["--stage", "uv"], ["--stage", "rig"]):
            with patch.object(sys, "argv", ["workflow", "prompt", *args]), contextlib.redirect_stdout(io.StringIO()) as out:
                workflow.main()
            text = out.getvalue()
            for rule in ("Aufgabenvertrag", "Prüfagent", "Vor großen Änderungen",
                         "Erst am Ende rendern", "tools/contract.py check"):
                self.assertIn(rule, text)
            self.assertNotIn("rendere den Ausgangsstand", text)
