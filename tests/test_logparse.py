"""Tests for qnxscope.logparse."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from qnxscope.logparse import analyse_log

FAILING_LOG = """\
qcc -Vgcc_ntoaarch64le -Wall -c main.c -o main.o
main.c:12:10: fatal error: sys/neutrino.h: No such file or directory
main.c:30:5: warning: implicit declaration of function 'MsgReceive'
qcc -Vgcc_ntoaarch64le -o app main.o sensor.o
/usr/lib/gcc/aarch64-nto-qnx/12/ld: sensor.o: in function 'poll': undefined reference to `MsgSend'
/usr/lib/gcc/aarch64-nto-qnx/12/ld: cannot find -lsensorhal: No such file or directory
collect2: error: ld returned 1 exit status
mkifs -v app.build app.ifs
mkifs: Unable to open 'app' for input: No such file or directory
make: *** [app] Error 1
"""

CLEAN_LOG = """\
qcc -Vgcc_ntox86_64 -Wall -c main.c -o main.o
qcc -Vgcc_ntox86_64 -o app main.o
mkifs -v app.build app.ifs
make: Leaving directory '/home/dev/app'
"""


class TestLogParse(unittest.TestCase):
    def test_failing_log(self):
        report = analyse_log(FAILING_LOG)
        s = report.summary()
        self.assertFalse(s["build_succeeded"])
        self.assertEqual(s["targets"], ["gcc_ntoaarch64le"])
        self.assertGreaterEqual(s["qcc_invocations"], 2)
        self.assertGreaterEqual(s["errors"], 5)
        self.assertEqual(s["warnings"], 1)
        cats = s["by_category"]
        self.assertGreaterEqual(cats.get("compile", 0), 2)
        self.assertGreaterEqual(cats.get("link", 0), 3)
        self.assertEqual(cats.get("mkifs"), 1)
        self.assertEqual(cats.get("make"), 1)

    def test_hints_attached(self):
        report = analyse_log(FAILING_LOG)
        hints = " ".join(d.hint or "" for d in report.diagnostics)
        self.assertIn("qnxsdp-env.sh", hints)          # missing QNX header
        self.assertIn("Neutrino API", hints)           # MsgSend undefined reference
        self.assertIn("search path", hints)            # mkifs unable to open

    def test_locations_parsed(self):
        report = analyse_log(FAILING_LOG)
        fatal = [d for d in report.diagnostics if d.file == "main.c" and d.line == 12]
        self.assertEqual(len(fatal), 1)
        self.assertEqual(fatal[0].level, "error")

    def test_clean_log(self):
        report = analyse_log(CLEAN_LOG)
        s = report.summary()
        self.assertTrue(s["build_succeeded"])
        self.assertEqual(s["errors"], 0)
        self.assertEqual(s["targets"], ["gcc_ntox86_64"])

    def test_qcc_not_found_hint(self):
        report = analyse_log("bash: qcc: command not found\n")
        self.assertEqual(len(report.errors), 1)
        self.assertIn("QNX Everywhere", report.errors[0].hint)


if __name__ == "__main__":
    unittest.main()
