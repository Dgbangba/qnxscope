"""Tests for qnxscope.generate and the CLI."""
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from qnxscope.generate import generate_project

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class TestGenerate(unittest.TestCase):
    def test_generate_aarch64(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = os.path.join(tmp, "demo")
            written = generate_project(dest, "demo")
            names = sorted(os.path.basename(p) for p in written)
            self.assertEqual(names, ["Makefile", "README.md", "demo.build", "main.c"])
            with open(os.path.join(dest, "Makefile")) as fh:
                self.assertIn("gcc_ntoaarch64le", fh.read())
            with open(os.path.join(dest, "main.c")) as fh:
                src = fh.read()
            self.assertIn("MsgReceive", src)
            self.assertIn("name_attach", src)
            self.assertIn("sys/neutrino.h", src)
            with open(os.path.join(dest, "demo.build")) as fh:
                self.assertIn("procnto", fh.read())

    def test_generate_x86_64(self):
        with tempfile.TemporaryDirectory() as tmp:
            generate_project(tmp, "demo64", target="x86_64")
            with open(os.path.join(tmp, "Makefile")) as fh:
                self.assertIn("gcc_ntox86_64", fh.read())

    def test_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            generate_project(tmp, "demo")
            with self.assertRaises(FileExistsError):
                generate_project(tmp, "demo")
            generate_project(tmp, "demo", force=True)  # must not raise

    def test_bad_target_and_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                generate_project(tmp, "demo", target="mips")
            with self.assertRaises(ValueError):
                generate_project(tmp, "bad name!")


class TestCli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "qnxscope", *args],
            cwd=ROOT, capture_output=True, text=True,
        )

    def test_version(self):
        r = self.run_cli("--version")
        self.assertEqual(r.returncode, 0)
        self.assertIn("qnxscope", r.stdout)

    def test_inspect_host_binary_expect_qnx_fails(self):
        if not os.path.exists("/bin/true"):
            self.skipTest("/bin/true not present")
        r = self.run_cli("inspect", "/bin/true", "--expect", "qnx")
        self.assertEqual(r.returncode, 1)
        self.assertIn("likely-linux", r.stdout)

    def test_inspect_missing_file(self):
        r = self.run_cli("inspect", "/nonexistent/binary")
        self.assertEqual(r.returncode, 2)

    def test_log_sample_fails(self):
        r = self.run_cli("log", os.path.join(ROOT, "examples/logs/sample-build.log"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("BUILD FAILED", r.stdout)

    def test_log_clean_sample_passes(self):
        r = self.run_cli("log", os.path.join(ROOT, "examples/logs/sample-build-clean.log"))
        self.assertEqual(r.returncode, 0)
        self.assertIn("BUILD SUCCEEDED", r.stdout)

    def test_check_sample_project(self):
        r = self.run_cli("check", os.path.join(ROOT, "examples/sample-qnx-project"), "--min-score", "90")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_gen_via_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = os.path.join(tmp, "genproj")
            r = self.run_cli("gen", dest, "--name", "genproj")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(os.path.exists(os.path.join(dest, "main.c")))


if __name__ == "__main__":
    unittest.main()
