import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch
from pathlib import Path

from freshness_gate.cli import main


class CliTests(unittest.TestCase):
    def run_cli(self, payload, *extra):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            path.write_text(
                payload if isinstance(payload, str) else json.dumps(payload),
                encoding="utf-8",
            )
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(
                    [
                        str(path),
                        "--from",
                        "2026-11-30",
                        "--to",
                        "2026-12-30",
                        *extra,
                    ]
                )
            return code, stdout.getvalue(), stderr.getvalue()

    def test_strict_stale_exit_code(self):
        code, stdout, _ = self.run_cli(
            {"important_changes": [{"date": "2026-09-21", "fact": "old"}]},
            "--strict",
        )
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(stdout)["summary"]["stale"], 1)

    def test_strict_invalid_date_exit_code(self):
        code, stdout, _ = self.run_cli(
            {"important_changes": [{"date": "2026-02-30", "fact": "invalid"}]},
            "--strict",
        )
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(stdout)["summary"]["invalid_date"], 1)

    def test_stdin_utf8_input(self):
        payload = {
            "important_changes": [
                {"date": "2026-12-18", "fact": "日本語の事実"}
            ]
        }
        stdin = io.TextIOWrapper(
            io.BytesIO(json.dumps(payload, ensure_ascii=False).encode("utf-8")),
            encoding="ascii",
            errors="strict",
        )
        stdout = io.StringIO()
        with patch("sys.stdin", stdin), redirect_stdout(stdout):
            code = main(["--from", "2026-11-30", "--to", "2026-12-30"])
        self.assertEqual(code, 0)
        result = json.loads(stdout.getvalue())
        self.assertEqual(
            result["important_changes"]["accepted"][0]["item"]["fact"],
            "日本語の事実",
        )

    def test_non_strict_stale_exit_code(self):
        code, _, _ = self.run_cli(
            {"important_changes": [{"date": "2026-09-21", "fact": "old"}]}
        )
        self.assertEqual(code, 0)

    def test_invalid_window_argument_exit_code(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as raised:
                main(["-", "--from", "2026-99-99", "--to", "2026-12-30"])
        self.assertEqual(raised.exception.code, 1)

    def test_non_hyphenated_window_date_formats_are_rejected(self):
        for value in ("20261230", "2026-W01-3"):
            with self.subTest(value=value):
                stdout = io.StringIO()
                stderr = io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as raised:
                        main(["-", "--from", value, "--to", "2026-12-30"])
                self.assertEqual(raised.exception.code, 1)

    def test_broken_json_exit_code(self):
        code, stdout, stderr = self.run_cli("{broken")
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("error", stderr)


if __name__ == "__main__":
    unittest.main()
