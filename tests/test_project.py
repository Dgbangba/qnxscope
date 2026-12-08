"""Tests for qnxscope.project."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from qnxscope.project import check_project


def write(root, rel, content):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(content)


GOOD_MAKEFILE = """\
TARGET ?= gcc_ntoaarch64le
QCC ?= qcc
app: main.c
\t$(QCC) -V$(TARGET) -Wall -o app main.c
"""

GOOD_MAIN = """\
#include <sys/neutrino.h>
#include <sys/dispatch.h>
int main(void) {
    name_attach_t *a = name_attach(0, "demo", 0);
    char buf[64];
    int rcvid = MsgReceive(a->chid, buf, sizeof(buf), 0);
    MsgReply(rcvid, 0, buf, sizeof(buf));
    return 0;
}
"""


class TestProjectCheck(unittest.TestCase):
    def test_good_project_scores_high(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "Makefile", GOOD_MAKEFILE)
            write(tmp, "main.c", GOOD_MAIN)
            write(tmp, "app.build", "[virtual=aarch64le,raw] .bootstrap = {\n    PATH=/proc/boot procnto-smp-instr\n}\n")
            write(tmp, "README.md", "# demo\nBuilt with QNX SDP 8.0, qcc, AArch64 QEMU target.\n")
            write(tmp, "LICENSE", "MIT License\n")
            report = check_project(tmp)
            self.assertGreaterEqual(report.score, 90)
            self.assertEqual(report.grade, "ready")
            self.assertIn("gcc_ntoaarch64le", report.targets)
            self.assertIn("sys/neutrino.h", report.qnx_headers)
            self.assertIn("MsgReceive", report.qnx_apis)
            self.assertEqual([f for f in report.findings if f.severity == "error"], [])

    def test_bare_project_scores_low(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "main.c", "int main(void){return 0;}\n")
            report = check_project(tmp)
            codes = {f.code for f in report.findings}
            self.assertIn("no-build-system", codes)
            self.assertIn("no-qnx-evidence", codes)
            self.assertLess(report.score, 70)

    def test_legacy_target_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "Makefile", "app: main.c\n\tqcc -Vgcc_ntoarmv7le -o app main.c\n")
            write(tmp, "main.c", GOOD_MAIN)
            report = check_project(tmp)
            legacy = [f for f in report.findings if f.code == "legacy-target"]
            self.assertEqual(len(legacy), 1)
            self.assertEqual(legacy[0].severity, "warn")

    def test_not_a_directory(self):
        with self.assertRaises(NotADirectoryError):
            check_project("/nonexistent/path/xyz")


if __name__ == "__main__":
    unittest.main()
