import json,sys,subprocess,unittest
from pathlib import Path
class Public(unittest.TestCase):
    def test_current_pins(self):
        root=Path(__file__).resolve().parent
        out=subprocess.check_output([sys.executable,"-m","harness_lab.inference.adapter_pins",str(root)],cwd=root)
        self.assertEqual(json.loads(out), {"harbor":"0.27.0","pi":"0.83.0"})
