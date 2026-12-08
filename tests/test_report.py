from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from evidencelens.engine import write_json
from evidencelens.report import write_report

class ReportTest(unittest.TestCase):
    def test_offline_export_includes_content_without_active_markup(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            write_json(root / "collection.json", {"model":"local","dossiers":[
                {"paper_id":"carpeta/estudio.txt","dossier":"dossier-0001.json"}]})
            write_json(root / "dossier-0001.json", {"reporting_gaps":["Dato no disponible"],"claims":[{
                "id":"C1","statement":"<b>120</b>","verdict":"Not supported","reported":120,"recalculated":112,
                "claim_source":{"file":"estudio.txt","line":2,"excerpt":"Total participantes: 120"},
                "evidence":[{"file":"tabla.csv","cells":[{"line":2,"column":1,"value":112}]}]}]})
            target = write_report(root)
            text = target.read_text(encoding="utf-8")
            for truth in ('href="#doc-1"', "Dato no disponible", "estudio.txt", "tabla.csv", "112",
                          "No respaldada", "Total participantes: 120", "Ver JSON original", "&lt;b&gt;120&lt;/b&gt;"):
                self.assertIn(truth, text)
            self.assertNotIn("<b>120</b></h3>", text)
            self.assertNotIn("<script", text)
            self.assertEqual(write_report(root), target)

    def test_keeps_unrelated_html(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            write_json(root / "collection.json", {"dossiers":[]})
            target = root / "informe.html"
            target.write_text("original")
            with self.assertRaises(ValueError):
                write_report(root)
            self.assertEqual(target.read_text(),"original")
