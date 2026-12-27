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
        self.doc["clothing"].update(mode="outside", reason="Studie ohne Kleidung")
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

    def test_only_measuring_is_allowed_on_accepted_work(self):
        with self.assertRaisesRegex(ValueError, "nicht zur Arbeit"):
            contract.validate(self.doc, before="modell")
        contract.validate(self.doc, before="modell", measure=True)
        self.doc["tasks"]["modell"]["state"] = "outside"
        with self.assertRaisesRegex(ValueError, "nicht zur Arbeit"):
            contract.validate(self.doc, before="modell", measure=True)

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
        self.doc["tasks"]["godot"]["state"] = "blocked"
        with contextlib.redirect_stderr(io.StringIO()) as err:
            contract.validate(self.doc)
        self.assertIn("Godot ausstehend", err.getvalue())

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

    def test_profile_contract_needs_real_evidence(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "figur.json"
            path.write_text("{}", encoding="utf-8")
            (Path(work) / "r01").mkdir()
            (Path(work) / "r01" / "solid front.png").write_bytes(b"bild")
            (Path(work) / "r01" / "solid.png").write_bytes(b"bild")
            (Path(work) / "leer.png").touch()
            task = self.doc["tasks"]["modell"]
            task["evidence"] = "x"
            contract.validate(self.doc, path=path)  # Ohne Pipeline 2.0 bleibt alles wie bisher
            self.doc["pipeline_v2"] = contract.template("Luma", "organic")["pipeline_v2"]
            for text in ("r01/solid.png", "Vergleich in r01\\solid.png, Kopf passt", "r01/solid front.png",
                         "Kopfbreite 0,82 m, Blatt 0,81 m"):
                with self.subTest(text=text):
                    task["evidence"] = text
                    contract.validate(self.doc, path=path)
            for text in ("x", "siehe Bilder von gestern", "12 mm", "r01", "r01/fehlt-noch-immer-1.png",
                         "leer.png", "figur.json", str(Path(work).resolve().parent / "fremd-datei-01.png")):
                with self.subTest(text=text), self.assertRaisesRegex(ValueError, "modell: (Prüfn|Nachweisd)"):
                    task["evidence"] = text
                    contract.validate(self.doc, path=path)
            path.write_text(json.dumps(dict(self.doc)), encoding="utf-8")
            source = Path(work) / "figur.blend"
            source.write_bytes(b"v1")
            with self.assertRaisesRegex(ValueError, "modell"):
                contract.check(path, source, seal=True)

    def test_init_without_profile_warns_and_keeps_old_contract(self):
        with tempfile.TemporaryDirectory() as work:
            for name, extra in (("alt.json", []), ("neu.json", ["--profile", "organic"])):
                path = Path(work) / name
                with patch.object(sys, "argv", ["contract", "init", str(path), "Luma", *extra]), \
                        contextlib.redirect_stdout(io.StringIO()) as out, \
                        contextlib.redirect_stderr(io.StringIO()) as err:
                    contract.main()
                self.assertEqual(out.getvalue().strip(), str(path))
                self.assertEqual("--profile organic" in err.getvalue(), not extra)
                self.assertEqual("pipeline_v2" in contract.read(path), bool(extra))

    def test_before_names_unaccepted_form(self):
        self.doc["pipeline_v2"] = {"profile": "organic"}
        self.doc["tasks"]["gesicht"]["state"] = "rework"
        self.doc["tasks"]["uv"]["state"] = "open"
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "figur.json"
            path.write_text(json.dumps(self.doc), encoding="utf-8")
            with patch.object(sys, "argv", ["contract", "before", str(path), "uv"]), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                contract.main()
        self.assertIn("Noch nicht abgenommen: gesicht.", err.getvalue())

    def test_prompt_always_contains_contract_and_final_render(self):
        for args in ([], ["--stage", "uv"], ["--stage", "rig"]):
            with patch.object(sys, "argv", ["workflow", "prompt", *args]), contextlib.redirect_stdout(io.StringIO()) as out:
                workflow.main()
            text = out.getvalue()
            for rule in ("Aufgabenvertrag", "Prüfagent", "Vor großen Änderungen",
                         "Erst am Ende rendern", "tools/contract.py check"):
                self.assertIn(rule, text)
            self.assertNotIn("rendere den Ausgangsstand", text)

    def test_clothing_default_and_legacy(self):
        new = contract.template("Neu")
        self.assertEqual(new["clothing"]["mode"], "GarmentCode")
        self.doc["clothing"] = new["clothing"]
        with self.assertRaisesRegex(ValueError, "GarmentCode"):
            contract.validate(self.doc)
        self.doc["clothing"]["mode"] = "outside"
        with self.assertRaisesRegex(ValueError, "Ausnahme"):
            contract.validate(self.doc)
        del self.doc["clothing"]
        with self.assertRaisesRegex(ValueError, "Kleidungsauftrag"):
            contract.validate(self.doc)
        self.doc["version"] = 1
        contract.validate(self.doc)

    def test_garment_receipt_binds_pattern_and_clears_previous_fit(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "auftrag.json"
            source = Path(work) / "figur.blend"
            source.write_bytes(b"sculpt")
            pattern = Path(work) / "mantel.json"
            panel = dict(vertices=[[0, 0], [3, 0], [2, -4]],
                         edges=[dict(endpoints=ends) for ends in [[0, 1], [1, 2], [2, 0]]])
            pattern.write_text(json.dumps(dict(panels={"A": panel}, stitches=[])), encoding="utf-8")
            self.doc["tasks"]["modell"]["state"] = "open"
            self.doc["clothing"] = dict(mode="GarmentCode", patterns={}, mesh="alt")
            path.write_text(json.dumps(self.doc), encoding="utf-8")
            contract.register_pattern(path, self.doc, pattern, contract.digest(pattern))
            doc = contract.read(path)
            self.assertEqual(doc["clothing"]["mesh"], "")
            doc["tasks"]["modell"]["state"] = "accepted"
            with self.assertRaisesRegex(ValueError, "Zuordnung"):
                contract.validate(doc)
            doc["clothing"]["mesh"] = "Bahn A am Bund geprüft"
            path.write_text(json.dumps(doc), encoding="utf-8")
            contract.check(path, source, seal=True)
            contract.check(path, source)
            pattern.write_bytes(b"{}")
            for seal in (False, True):
                with self.assertRaisesRegex(ValueError, "Schnitt verändert"):
                    contract.check(path, source, seal=seal)
            with self.assertRaisesRegex(ValueError, "Vertragsordner"):
                contract.pattern_key(path, path.parent.parent / "extern.json")
