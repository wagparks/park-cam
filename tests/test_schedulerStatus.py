"""Permanent regression tests for read-only scheduler inspection."""

import hashlib
import json
import subprocess
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from utilities.raspberrypi import scheduler_status as status


MODULE = "utilities.raspberrypi.scheduler_status"


class TestSchedulerStatus(unittest.TestCase):

    def setUp(self):

        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)

        self.production = self.root / "snapshot.sh"
        self.development = self.root / "development.sh"

    def create_script(self, path=None, mode=0o700):

        if path is None:
            path = self.production

        path.write_text(
            "Synthetic script; must never execute.",
            encoding="utf-8",
        )

        path.chmod(mode)

        return path

    def entry(self, command):

        return f"*/5 * * * * {command}\n"

    def inspect(self, crontab):

        return status.inspect_schedule(
            self.production,
            crontab,
        )

    def read_crontab(
        self,
        *,
        returncode=0,
        stdout=b"",
        stderr=b"",
    ):

        completed = subprocess.CompletedProcess(
            args=["crontab", "-l"],
            returncode=returncode,
            stdout=stdout,
            stderr=stderr,
        )

        with patch(
            f"{MODULE}.shutil.which",
            return_value="/usr/bin/crontab",
        ), patch(
            f"{MODULE}.subprocess.run",
            return_value=completed,
        ) as runner:

            result = status.read_current_crontab()

            runner.assert_called_once()

        return result, runner

    def test_missing_script(self):

        self.assertEqual(
            status.inspect_scheduler_script(
                self.production
            ),
            "missing",
        )

    def test_available_script(self):

        self.create_script()

        self.assertEqual(
            status.inspect_scheduler_script(
                self.production
            ),
            "available",
        )

    def test_nonexecutable_script(self):

        self.create_script(mode=0o600)

        with patch(
            f"{MODULE}.os.access",
            return_value=False,
        ):

            self.assertEqual(
                status.inspect_scheduler_script(
                    self.production
                ),
                "inaccessible",
            )

    def test_directory_is_not_script(self):

        self.production.mkdir()

        self.assertEqual(
            status.inspect_scheduler_script(
                self.production
            ),
            "invalid",
        )

    def test_script_permission_error(self):

        with patch.object(
            Path,
            "stat",
            side_effect=PermissionError(),
        ):

            self.assertEqual(
                status.inspect_scheduler_script(
                    self.production
                ),
                "inaccessible",
            )

    def test_script_operational_error(self):

        with patch.object(
            Path,
            "stat",
            side_effect=OSError(),
        ):

            self.assertEqual(
                status.inspect_scheduler_script(
                    self.production
                ),
                "unknown",
            )

    def test_unavailable_crontab(self):

        self.assertEqual(
            self.inspect(None),
            ("unknown", None),
        )

    def test_empty_crontab(self):

        self.assertEqual(
            self.inspect(""),
            ("not_observed", 0),
        )

    def test_direct_invocation(self):

        self.assertEqual(
            self.inspect(
                self.entry(self.production)
            ),
            ("configured", 1),
        )

    def test_explicit_shell_invocation(self):

        for shell in status.SUPPORTED_SHELLS:

            with self.subTest(shell=shell):

                self.assertEqual(
                    self.inspect(
                        self.entry(
                            f"{shell} {self.production}"
                        )
                    ),
                    ("configured", 1),
                )

    def test_quoted_script_path(self):

        self.assertEqual(
            self.inspect(
                self.entry(
                    f'"{self.production}"'
                )
            ),
            ("configured", 1),
        )

    def test_script_path_with_spaces(self):

        script = self.root / "script with spaces.sh"

        self.assertEqual(
            status.inspect_schedule(
                script,
                self.entry(f'"{script}"'),
            ),
            ("configured", 1),
        )

    def test_supported_cron_macros(self):

        for macro in status.SUPPORTED_CRON_MACROS:

            with self.subTest(macro=macro):

                self.assertEqual(
                    self.inspect(
                        f"{macro} {self.production}\n"
                    ),
                    ("configured", 1),
                )

    def test_unsupported_cron_macro(self):

        self.assertEqual(
            self.inspect(
                f"@unknown {self.production}\n"
            ),
            ("unknown", None),
        )

    def test_multiple_matching_entries(self):

        self.assertEqual(
            self.inspect(
                self.entry(self.production)
                + f"@reboot {self.production}\n"
            ),
            ("configured", 2),
        )

    def test_comments_and_blank_lines(self):

        self.assertEqual(
            self.inspect(
                "\n"
                f"# */5 * * * * {self.production}\n"
                "   # Comment\n"
            ),
            ("not_observed", 0),
        )

    def test_environment_assignments(self):

        self.assertEqual(
            self.inspect(
                "MAILTO=example@example.invalid\n"
                "SHELL = /bin/bash\n"
                "PRIVATE_VALUE=SYNTHETIC_SECRET\n"
            ),
            ("not_observed", 0),
        )

    def test_unrelated_script(self):

        self.assertEqual(
            self.inspect(
                self.entry(self.development)
            ),
            ("not_observed", 0),
        )

    def test_partial_path_match_rejected(self):

        self.assertEqual(
            self.inspect(
                self.entry(
                    f"{self.production}.backup"
                )
            ),
            ("not_observed", 0),
        )

    def test_ambiguous_shell_commands(self):

        commands = (
            f"cd /tmp && {self.production}",
            f"{self.production} > /tmp/log",
            f"{self.production} | /bin/cat",
            f"{self.production}; /bin/true",
            "$HOME/snapshot.sh",
            "snapshot.sh",
            f"/bin/bash -c '{self.production}'",
            f"{self.production}%unexpected",
            '"unterminated',
            f"{self.production}\x00",
        )

        for command in commands:

            with self.subTest(command=command):

                self.assertEqual(
                    self.inspect(
                        self.entry(command)
                    ),
                    ("unknown", None),
                )

    def test_malformed_cron_entries(self):

        for content in (
            "malformed cron entry\n",
            "*/5 * * * *\n",
            f"? * * * * {self.production}\n",
            "@reboot\n",
        ):

            with self.subTest(content=content):

                self.assertEqual(
                    self.inspect(content),
                    ("unknown", None),
                )

    def test_recognized_entry_with_ambiguity(self):

        self.assertEqual(
            self.inspect(
                self.entry(self.production)
                + "malformed cron entry\n"
            ),
            ("configured", 1),
        )

    def test_sanitized_scheduler_response(self):

        self.create_script()

        result = status.inspect_scheduler(
            self.production,
            self.entry(self.production)
            + "PRIVATE_VALUE=SYNTHETIC_SECRET\n",
        )

        self.assertEqual(
            result,
            {
                "script_status": "available",
                "schedule_status": "configured",
                "matching_entries": 1,
            },
        )

        self.assertNotIn(
            "SYNTHETIC_SECRET",
            json.dumps(result),
        )

    def test_independent_environment_schedules(self):

        self.create_script(self.production)
        self.create_script(self.development)

        crontab = (
            self.entry(self.production)
            + self.entry(self.development)
            + f"@reboot {self.development}\n"
        )

        production = status.inspect_scheduler(
            self.production,
            crontab,
        )

        development = status.inspect_scheduler(
            self.development,
            crontab,
        )

        self.assertEqual(
            production["matching_entries"],
            1,
        )

        self.assertEqual(
            development["matching_entries"],
            2,
        )

    def test_missing_script_with_configured_schedule(self):

        result = status.inspect_scheduler(
            self.production,
            self.entry(self.production),
        )

        self.assertEqual(
            result,
            {
                "script_status": "missing",
                "schedule_status": "configured",
                "matching_entries": 1,
            },
        )

    def test_script_contents_and_metadata_preserved(self):

        self.create_script()

        before = self.production.stat()

        digest = hashlib.sha256(
            self.production.read_bytes()
        ).hexdigest()

        with patch(
            f"{MODULE}.subprocess.run"
        ) as runner:

            status.inspect_scheduler(
                self.production,
                self.entry(self.production),
            )

            runner.assert_not_called()

        after = self.production.stat()

        self.assertEqual(
            hashlib.sha256(
                self.production.read_bytes()
            ).hexdigest(),
            digest,
        )

        self.assertEqual(
            before.st_ino,
            after.st_ino,
        )

        self.assertEqual(
            before.st_mtime_ns,
            after.st_mtime_ns,
        )

        self.assertEqual(
            before.st_mode,
            after.st_mode,
        )

    def test_unavailable_crontab_executable(self):

        with patch(
            f"{MODULE}.shutil.which",
            return_value=None,
        ), patch(
            f"{MODULE}.subprocess.run"
        ) as runner:

            self.assertIsNone(
                status.read_current_crontab()
            )

            runner.assert_not_called()

    def test_fixed_read_only_crontab_invocation(self):

        result, runner = self.read_crontab(
            stdout=b"# Synthetic crontab\n",
        )

        self.assertEqual(
            result,
            "# Synthetic crontab\n",
        )

        arguments = runner.call_args

        self.assertEqual(
            arguments.args[0],
            ["/usr/bin/crontab", "-l"],
        )

        self.assertEqual(
            arguments.kwargs["timeout"],
            status.CRONTAB_TIMEOUT_SECONDS,
        )

        self.assertEqual(
            arguments.kwargs["env"]["LC_ALL"],
            "C",
        )

        self.assertTrue(
            arguments.kwargs["capture_output"]
        )

        self.assertFalse(
            arguments.kwargs.get("shell", False)
        )

    def test_no_installed_crontab(self):

        result, _ = self.read_crontab(
            returncode=1,
            stderr=b"no crontab for synthetic-user\n",
        )

        self.assertEqual(result, "")

    def test_crontab_error_sanitized(self):

        result, _ = self.read_crontab(
            returncode=1,
            stderr=b"SYNTHETIC_PRIVATE_ERROR",
        )

        self.assertIsNone(result)

    def test_nonzero_exit_with_stdout(self):

        result, _ = self.read_crontab(
            returncode=1,
            stdout=b"Unexpected output",
            stderr=b"no crontab for synthetic-user\n",
        )

        self.assertIsNone(result)

    def test_crontab_timeout(self):

        with patch(
            f"{MODULE}.shutil.which",
            return_value="/usr/bin/crontab",
        ), patch(
            f"{MODULE}.subprocess.run",
            side_effect=subprocess.TimeoutExpired(
                cmd="crontab",
                timeout=5,
            ),
        ):

            self.assertIsNone(
                status.read_current_crontab()
            )

    def test_crontab_operational_error(self):

        with patch(
            f"{MODULE}.shutil.which",
            return_value="/usr/bin/crontab",
        ), patch(
            f"{MODULE}.subprocess.run",
            side_effect=OSError(
                "SYNTHETIC_PRIVATE_ERROR"
            ),
        ):

            self.assertIsNone(
                status.read_current_crontab()
            )

    def test_invalid_crontab_encoding(self):

        result, _ = self.read_crontab(
            stdout=b"\xff\xfe",
        )

        self.assertIsNone(result)

    def test_oversized_crontab_stdout(self):

        result, _ = self.read_crontab(
            stdout=b"x" * (
                status.MAX_CRONTAB_BYTES + 1
            ),
        )

        self.assertIsNone(result)

    def test_oversized_crontab_stderr(self):

        result, _ = self.read_crontab(
            stderr=b"x" * (
                status.MAX_CRONTAB_BYTES + 1
            ),
        )

        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
