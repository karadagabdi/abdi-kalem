"""Komut satırı ve tek örnek garantisi."""
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

from abdi_kalem.app import UsageError, parse_args

ROOT = Path(__file__).resolve().parents[1]


class ParseArgsTest(unittest.TestCase):
    def test_commands(self):
        self.assertIsNone(parse_args([]))
        self.assertEqual(parse_args(["--gecis"]), "toggle")
        self.assertEqual(parse_args(["--toggle"]), "toggle")
        self.assertEqual(parse_args(["--fare"]), "pass")
        self.assertEqual(parse_args(["--arka-plan"]), "background")
        self.assertEqual(parse_args(["--kapat"]), "quit")
        self.assertEqual(parse_args(["--ciz", "-h"]), "help")

    def test_unknown_option(self):
        with self.assertRaises(UsageError):
            parse_args(["--bilinmeyen"])


def launch(*args):
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    return subprocess.Popen([sys.executable, "-m", "abdi_kalem", *args], env=env, cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_all(procs, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end and any(p.poll() is None for p in procs):
        time.sleep(0.1)
    return [p.poll() for p in procs]


class SingleInstanceTest(unittest.TestCase):
    def test_simultaneous_starts_give_one_instance(self):
        procs = [launch("--fare") for _ in range(3)]
        self.addCleanup(lambda: [p.kill() for p in procs if p.poll() is None])
        time.sleep(4)
        running = [p for p in procs if p.poll() is None]
        self.assertEqual(len(running), 1, "tam olarak bir örnek çalışmalı")
        self.assertTrue(all(p.returncode == 0 for p in procs if p.poll() is not None))
        closer = launch("--kapat")
        self.assertEqual(wait_all([closer, *running], 10), [0, 0])


if __name__ == "__main__":
    unittest.main()
