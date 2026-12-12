"""install.py must treat a CRLF file (cloned on Windows) the same as an LF one."""
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT))
import install  # noqa: E402


class CrlfTest(unittest.TestCase):
    def test_status_ignores_line_endings(self):
        with tempfile.TemporaryDirectory() as d:
            a, b, c = Path(d, "a.md"), Path(d, "b.md"), Path(d, "c.md")
            a.write_bytes(b"uno\ndos\n")
            b.write_bytes(b"uno\r\ndos\r\n")
            c.write_bytes(b"uno\ntres\n")
            self.assertEqual(install.status(a, b), "same")
            self.assertEqual(install.status(a, c), "differs")


if __name__ == "__main__":
    unittest.main()
