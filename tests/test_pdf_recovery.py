from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from pypdf.errors import LimitReachedError
from evidencelens.audit import read_source


class PdfRecoveryTest(unittest.TestCase):
    def test_keeps_original_page_numbers_and_marks_unreadable_page(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            paper = root / "paper.pdf"
            paper.write_bytes(b"synthetic")
            warnings = []
            with patch("pypdf.PdfReader") as reader:
                reader.return_value.pages = [
                    Mock(**{"extract_text.return_value":"page one"}),
                    Mock(**{"extract_text.side_effect":LimitReachedError("bounded")}),
                    Mock(**{"extract_text.return_value":"page three"}),
                ]
                self.assertEqual(read_source(paper, root, warnings), ["page one", "", "page three"])
            self.assertEqual(len(warnings), 1)
            self.assertIn("pagina 2", warnings[0])
