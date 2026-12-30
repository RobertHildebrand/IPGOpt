import importlib.util
import json
import base64
import unittest
from pathlib import Path


class Tutorials(unittest.TestCase):
    def test_notebooks(self):
        files = sorted(
            (Path(__file__).resolve().parents[1] / "tutorials").glob("*.ipynb")
        )
        self.assertEqual(len(files), 10)
        for f in files:
            with self.subTest(name=f.name):
                cells = json.loads(f.read_text())["cells"]
                prose = "\n".join("".join(c["source"]) for c in cells if c["cell_type"] == "markdown")
                self.assertIn("$$", prose)
                self.assertIn("## Try it", prose)
                figures = [c for c in cells if "attachment:figure.png" in "".join(c["source"])]
                self.assertEqual(len(figures), 1)
                image = figures[0]["attachments"]["figure.png"]["image/png"]
                self.assertTrue(base64.b64decode(image, validate=True).startswith(b"\x89PNG\r\n\x1a\n"))
                if f.name.startswith(("09","10")) and not importlib.util.find_spec("gurobipy"):
                    self.skipTest("Optional Gurobi notebook")
                scope = {}
                for cell in cells:
                    if cell["cell_type"] == "code":
                        exec(compile("".join(cell["source"]), str(f), "exec"), scope)
