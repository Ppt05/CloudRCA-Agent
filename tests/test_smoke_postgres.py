"""Subprocess handles and failure cleanup; no PostgreSQL or external configuration."""

from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from scripts.smoke_postgres import _run, main


class SmokePostgresTests(unittest.TestCase):
    def test_inherited_output_handles_do_not_delay_exit_or_timeout(self):
        for hangs in (False, True):
            with self.subTest(timeout=hangs), TemporaryDirectory() as directory:
                pid_file = Path(directory) / "child.pid"
                command = [sys.executable, "-c", "\n".join([
                    "import pathlib, subprocess, sys, time",
                    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(15)'], stdout=sys.stdout, stderr=sys.stderr)",
                    "pathlib.Path(sys.argv[1]).write_text(str(child.pid))",
                    "print('ready', flush=True)",
                    "print('diagnostic', file=sys.stderr, flush=True)",
                    "time.sleep(15)" if hangs else "",
                ]), str(pid_file)]
                try:
                    started = time.monotonic()
                    if hangs:
                        with self.assertRaises(subprocess.TimeoutExpired):
                            _run(command, env=None, timeout=2)
                    else:
                        result = _run(command, env=None, timeout=2)
                        self.assertEqual(result.returncode, 0)
                        self.assertEqual(result.stdout.strip(), "ready")
                        self.assertEqual(result.stderr.strip(), "diagnostic")
                    self.assertLess(time.monotonic() - started, 5)
                    self.assertTrue(pid_file.exists(), "Parent must start a child holding both output handles")
                finally:
                    if pid_file.exists():
                        try:
                            os.kill(int(pid_file.read_text()), signal.SIGTERM)
                        except ProcessLookupError:
                            pass

    def test_start_timeout_reports_safe_stage_and_still_stops_private_cluster(self):
        for stop_fails in (False, True):
            with self.subTest(stop_fails=stop_fails), TemporaryDirectory() as directory:
                output = StringIO()
                commands = []

                def run(command, **kwargs):
                    commands.append(command)
                    data = Path(command[command.index("-D") + 1])
                    self.assertTrue(data.is_relative_to(Path(directory).resolve() / ".local/pg-smoke"))
                    if "--pwfile" in command:
                        data.mkdir()
                        (data / "PG_VERSION").touch()
                    elif command[-1] == "start":
                        raise subprocess.TimeoutExpired(["synthetic-credential-withheld"], 40)
                    elif command[-1] == "stop" and stop_fails:
                        raise RuntimeError("synthetic-credential-withheld")
                    return subprocess.CompletedProcess(command, 0, "", "")

                with (patch("scripts.smoke_postgres.__file__", str(Path(directory) / "scripts/smoke_postgres.py")),
                      patch.object(sys, "argv", ["smoke_postgres", "--pg-bin", "unused"]),
                      patch("scripts.smoke_postgres._run", side_effect=run), redirect_stdout(output),
                      self.assertRaises(SystemExit) as caught):
                    main()
                self.assertEqual(caught.exception.code, 1)
                events = [json.loads(line) for line in output.getvalue().splitlines()]
                self.assertEqual([event["stage"] for event in events if "stage" in event], [
                    "initialize_private_cluster", "start_private_cluster", "start_private_cluster", "stop_private_cluster"])
                self.assertEqual(events[2]["reason"], "command_timeout")
                self.assertEqual(events[-1]["private_postgresql_stop"], "unverified" if stop_fails else "verified")
                self.assertEqual(commands[-1][-1], "stop")
                self.assertNotIn("synthetic-credential-withheld", output.getvalue())
                self.assertNotIn("native_postgresql_persistence", output.getvalue())


if __name__ == "__main__":
    unittest.main()
