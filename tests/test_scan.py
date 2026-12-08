from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evidencelens.cli import main
from evidencelens.scan import scan_directory, DEFAULT_MODEL


class ScanTest(unittest.TestCase):
    def test_one_path_command_preserves_names(self):
        with TemporaryDirectory() as tmp:
            top = Path(tmp)
            folder = top / "Carpeta con espacios"
            nested = folder / "subfolder"
            nested.mkdir(parents=True)
            (folder / "much data.TXT").write_text("Total participants: 120", encoding="utf-8")
            (nested / "other name.txt").write_text("Total participants: 40", encoding="utf-8")
            (nested / "excluded.bin").write_bytes(b"ignored")
            target = top / "result"
            out, err = StringIO(), StringIO()
            with patch("evidencelens.cli.default_output", return_value=target), \
                 patch("evidencelens.scan.require_model") as check, \
                 patch("evidencelens.engine.discover", return_value=[]), redirect_stdout(out), redirect_stderr(err):
                main([str(folder)])
            check.assert_called_once_with(DEFAULT_MODEL)
            summary = json.loads((target / "collection.json").read_text())
            self.assertEqual(summary["paper_count"], 2)
            self.assertEqual(summary["skipped"], 1)
            for record in summary["dossiers"]:
                doc = json.loads((target / record["dossier"]).read_text())
                self.assertEqual(doc["claims"][0]["claim_source"]["file"], record["paper_id"])
                self.assertTrue((folder / record["paper_id"]).is_file())
            self.assertIn(str(target), out.getvalue())
            self.assertIn("[2/2]", err.getvalue())
            self.assertFalse((folder / "resultados").exists())

    def test_scan_refuses_output_inside_input(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            with self.assertRaisesRegex(ValueError, "fuera de la carpeta"):
                scan_directory(folder, folder / "result", model=None)
