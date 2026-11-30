#!/usr/bin/env python3
import importlib.util
import unittest
from pathlib import Path
spec = importlib.util.spec_from_file_location("gate", Path(__file__).resolve().parents[1] / "rafcodephi_operational_profile.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
def status(name="gzip", arch="arm", state="install ok installed"):
    return f"Package: {name}\nArchitecture: {arch}\nStatus: {state}\n"
class Tests(unittest.TestCase):
    def test_arm(self): gate.check_status(status(), ["gzip"], "arm")
    def test_all(self): gate.check_status(status(arch="all"), ["gzip"], "aarch64")
    def test_absent(self):
        with self.assertRaises(ValueError): gate.check_status(status(), ["gzip","tar"], "arm")
    def test_wrong_abi(self):
        with self.assertRaises(ValueError): gate.check_status(status(), ["gzip"], "aarch64")
    def test_unpacked(self):
        with self.assertRaises(ValueError): gate.check_status(status(state="install ok unpacked"), ["gzip"], "arm")
    def test_duplicate(self):
        with self.assertRaises(ValueError): gate.check_status(status()+"\n"+status(), ["gzip"], "arm")
if __name__ == "__main__": unittest.main()
