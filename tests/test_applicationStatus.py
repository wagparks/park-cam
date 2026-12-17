"""Permanent regression tests for application status collection."""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from utilities.configuration import UtilityConfigurationError

from utilities.raspberrypi import application_status as status

from utilities.raspberrypi.system_health import (
    UnsupportedPlatformError,
)


MODULE = "utilities.raspberrypi.application_status"


class TestApplicationStatus(unittest.TestCase):

    def setUp(self):

        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name).resolve()

        self.production = self.root / "park-cam"
        self.development = self.root / "park-cam-dev"

        self.production.mkdir()
        self.development.mkdir()

        self.config = self.development / "config.json"

        self.applications = {
            "production": {
                "directory": self.production,
                "configuration": (
                    self.production / "config.json"
                ),
                "scheduler_command": (
                    self.root / "snapshot.sh"
                ),
            },
            "development": {
                "directory": self.development,
                "configuration": self.config,
                "scheduler_command": (
                    self.development / "scheduler.sh"
                ),
            },
        }

        self.maintenance_config = {
            "schema_version": 1,
            "applications": self.applications,
        }

    def write_config(self, value, path=None):

        if path is None:
            path = self.config

        path.write_text(
            json.dumps(value),
            encoding="utf-8",
        )

    def valid_config(self):

        return {
            "environment": "development",
            "locking": {"enabled": True},
            "private_value": "SYNTHETIC_SECRET",
        }

    def inspect_config(self):

        return status.inspect_configuration(
            self.config,
            "development",
        )

    def initialize_applications(self):

        for environment, application in (
            self.applications.items()
        ):

            self.write_config(
                {
                    "environment": environment,
                    "locking": {"enabled": True},
                    "private_value": "SYNTHETIC_SECRET",
                },
                application["configuration"],
            )

            script = application["scheduler_command"]

            script.write_text(
                "Synthetic script; must never execute.",
                encoding="utf-8",
            )

            script.chmod(0o700)

    def collect(self, crontab=None):

        with patch(
            f"{MODULE}.platform.system",
            return_value="Linux",
        ), patch(
            f"{MODULE}.load_maintenance_configuration",
            return_value=self.maintenance_config,
        ), patch(
            f"{MODULE}.read_current_crontab",
            return_value=crontab,
        ) as reader:

            result = status.collect_application_status()

            reader.assert_called_once_with()

        return result

    def initialize_repository(self):

        git = shutil.which("git")

        self.assertIsNotNone(
            git,
            "Git is required for development tests",
        )

        environment = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("GIT_")
        }

        environment.update({
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_NAME": "Synthetic Test",
            "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "Synthetic Test",
            "GIT_COMMITTER_EMAIL": "test@example.invalid",
        })

        def run(*arguments):

            return subprocess.check_output(
                [
                    git,
                    "-C",
                    str(self.development),
                    *arguments,
                ],
                env=environment,
                stderr=subprocess.PIPE,
                text=True,
                timeout=10,
            ).strip()

        run("init", "-q", "-b", "develop")

        run(
            "-c",
            "commit.gpgsign=false",
            "commit",
            "--allow-empty",
            "-q",
            "-m",
            "Synthetic test commit",
        )

        return run

    def test_available_directory(self):

        self.assertEqual(
            status.inspect_directory(
                self.development
            ),
            {
                "path": str(self.development),
                "status": "available",
            },
        )

    def test_missing_directory(self):

        result = status.inspect_directory(
            self.root / "missing"
        )

        self.assertEqual(
            result["status"],
            "missing",
        )

    def test_invalid_directory_type(self):

        self.config.write_text(
            "{}",
            encoding="utf-8",
        )

        self.assertEqual(
            status.inspect_directory(
                self.config
            )["status"],
            "invalid",
        )

    def test_inaccessible_directory(self):

        with patch(
            f"{MODULE}.os.access",
            return_value=False,
        ):

            self.assertEqual(
                status.inspect_directory(
                    self.development
                )["status"],
                "inaccessible",
            )

    def test_directory_permission_error(self):

        with patch.object(
            Path,
            "stat",
            side_effect=PermissionError(),
        ):

            self.assertEqual(
                status.inspect_directory(
                    self.development
                )["status"],
                "inaccessible",
            )

    def test_directory_operational_error(self):

        with patch.object(
            Path,
            "stat",
            side_effect=OSError(),
        ):

            self.assertEqual(
                status.inspect_directory(
                    self.development
                )["status"],
                "unknown",
            )

    def test_valid_application_configuration(self):

        self.write_config(
            self.valid_config()
        )

        self.assertEqual(
            self.inspect_config(),
            {
                "status": "available",
                "environment": "development",
                "environment_matches": True,
                "validation_scope": "basic",
            },
        )

    def test_private_configuration_not_exposed(self):

        self.write_config(
            self.valid_config()
        )

        self.assertNotIn(
            "SYNTHETIC_SECRET",
            json.dumps(self.inspect_config()),
        )

    def test_missing_configuration(self):

        result = self.inspect_config()

        self.assertEqual(
            result["status"],
            "missing",
        )

        self.assertEqual(
            result["validation_scope"],
            "none",
        )

    def test_cross_environment_configuration(self):

        self.write_config({
            "environment": "production",
        })

        result = self.inspect_config()

        self.assertEqual(
            result["status"],
            "invalid",
        )

        self.assertFalse(
            result["environment_matches"]
        )

    def test_missing_or_unknown_environment(self):

        for value in (
            {},
            {"environment": None},
            {"environment": "unknown"},
            {"environment": []},
        ):

            with self.subTest(value=value):

                self.write_config(value)

                result = self.inspect_config()

                self.assertEqual(
                    result["status"],
                    "invalid",
                )

                self.assertIsNone(
                    result["environment"]
                )

    def test_malformed_configuration(self):

        self.config.write_text(
            "{invalid",
            encoding="utf-8",
        )

        self.assertEqual(
            self.inspect_config()["status"],
            "invalid",
        )

    def test_non_dictionary_configuration(self):

        for value in (
            None,
            [],
            "invalid",
            1,
        ):

            with self.subTest(value=value):

                self.write_config(value)

                self.assertEqual(
                    self.inspect_config()["status"],
                    "invalid",
                )

    def test_duplicate_configuration_keys(self):

        self.config.write_text(
            '{"environment":"development",'
            '"environment":"production"}',
            encoding="utf-8",
        )

        self.assertEqual(
            self.inspect_config()["status"],
            "invalid",
        )

    def test_nonstandard_json_constants(self):

        for constant in (
            "NaN",
            "Infinity",
            "-Infinity",
        ):

            with self.subTest(constant=constant):

                self.config.write_text(
                    '{"environment":"development",'
                    f'"value":{constant}' + "}",
                    encoding="utf-8",
                )

                self.assertEqual(
                    self.inspect_config()["status"],
                    "invalid",
                )

    def test_invalid_configuration_encoding(self):

        self.config.write_bytes(
            b"\xff\xfe"
        )

        self.assertEqual(
            self.inspect_config()["status"],
            "invalid",
        )

    def test_oversized_configuration(self):

        self.config.write_bytes(
            b"x" * (
                status.MAX_APPLICATION_CONFIG_BYTES + 1
            )
        )

        self.assertEqual(
            self.inspect_config()["status"],
            "invalid",
        )

    def test_configuration_fifo_rejected(self):

        os.mkfifo(self.config)

        self.assertEqual(
            self.inspect_config()["status"],
            "invalid",
        )

    def test_configuration_directory_rejected(self):

        self.config.mkdir()

        self.assertEqual(
            self.inspect_config()["status"],
            "invalid",
        )

    def test_configuration_symlink_not_followed(self):

        other = self.root / "other.json"

        self.write_config(
            self.valid_config(),
            other,
        )

        self.config.symlink_to(other)

        result = self.inspect_config()

        self.assertIn(
            result["status"],
            {"unknown", "invalid"},
        )

        self.assertIsNone(
            result["environment"]
        )

    def test_configuration_permission_error(self):

        with patch(
            f"{MODULE}.os.open",
            side_effect=PermissionError(),
        ):

            self.assertEqual(
                self.inspect_config()["status"],
                "inaccessible",
            )

    def test_configuration_operational_error(self):

        with patch(
            f"{MODULE}.os.open",
            side_effect=OSError(
                "SYNTHETIC_PRIVATE_ERROR"
            ),
        ):

            result = self.inspect_config()

        self.assertEqual(
            result["status"],
            "unknown",
        )

        self.assertNotIn(
            "SYNTHETIC_PRIVATE_ERROR",
            json.dumps(result),
        )

    def test_configuration_contents_preserved(self):

        self.write_config(
            self.valid_config()
        )

        before = self.config.stat()

        digest = hashlib.sha256(
            self.config.read_bytes()
        ).hexdigest()

        self.inspect_config()

        after = self.config.stat()

        self.assertEqual(
            hashlib.sha256(
                self.config.read_bytes()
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

    def test_missing_python_interpreter(self):

        self.assertEqual(
            status.inspect_python(
                self.development
            ),
            {"status": "missing"},
        )

    def test_available_python_interpreter(self):

        interpreter = (
            self.development / ".venv/bin/python"
        )

        interpreter.parent.mkdir(parents=True)

        interpreter.write_text(
            "Synthetic executable; must never execute.",
            encoding="utf-8",
        )

        interpreter.chmod(0o700)

        with patch(
            f"{MODULE}.subprocess.run"
        ) as runner:

            result = status.inspect_python(
                self.development
            )

            runner.assert_not_called()

        self.assertEqual(
            result,
            {"status": "available"},
        )

    def test_nonexecutable_python_interpreter(self):

        interpreter = (
            self.development / ".venv/bin/python"
        )

        interpreter.parent.mkdir(parents=True)
        interpreter.touch()

        with patch(
            f"{MODULE}.os.access",
            return_value=False,
        ):

            self.assertEqual(
                status.inspect_python(
                    self.development
                ),
                {"status": "inaccessible"},
            )

    def test_python_interpreter_symlink(self):

        interpreter = (
            self.development / ".venv/bin/python"
        )

        interpreter.parent.mkdir(parents=True)

        target = self.root / "synthetic-python"

        target.touch()
        target.chmod(0o700)

        interpreter.symlink_to(target)

        self.assertEqual(
            status.inspect_python(
                self.development
            ),
            {"status": "available"},
        )

    def test_invalid_python_interpreter_type(self):

        interpreter = (
            self.development / ".venv/bin/python"
        )

        interpreter.mkdir(parents=True)

        self.assertEqual(
            status.inspect_python(
                self.development
            ),
            {"status": "invalid"},
        )

    def test_missing_repository(self):

        self.assertEqual(
            status.inspect_repository(
                self.development
            ),
            {
                "status": "missing",
                "branch": None,
                "commit": None,
            },
        )

    def test_repository_branch_and_commit(self):

        run = self.initialize_repository()

        commit = run("rev-parse", "HEAD")

        self.assertEqual(
            status.inspect_repository(
                self.development
            ),
            {
                "status": "available",
                "branch": "develop",
                "commit": commit,
            },
        )

    def test_detached_repository_head(self):

        run = self.initialize_repository()

        commit = run("rev-parse", "HEAD")

        run("checkout", "--detach", "-q", commit)

        self.assertEqual(
            status.inspect_repository(
                self.development
            ),
            {
                "status": "available",
                "branch": None,
                "commit": commit,
            },
        )

    def test_repository_git_unavailable(self):

        self.initialize_repository()

        with patch(
            f"{MODULE}.shutil.which",
            return_value=None,
        ):

            result = status.inspect_repository(
                self.development
            )

        self.assertEqual(
            result["status"],
            "unavailable",
        )

    def test_repository_git_timeout(self):

        self.initialize_repository()

        with patch(
            f"{MODULE}.subprocess.run",
            side_effect=subprocess.TimeoutExpired(
                cmd="git",
                timeout=5,
            ),
        ):

            result = status.inspect_repository(
                self.development
            )

        self.assertEqual(
            result["status"],
            "unknown",
        )

    def test_repository_git_error_sanitized(self):

        self.initialize_repository()

        with patch(
            f"{MODULE}.subprocess.run",
            side_effect=OSError(
                "SYNTHETIC_PRIVATE_ERROR"
            ),
        ):

            result = status.inspect_repository(
                self.development
            )

        self.assertEqual(
            result["status"],
            "unknown",
        )

        self.assertNotIn(
            "SYNTHETIC_PRIVATE_ERROR",
            json.dumps(result),
        )

    def test_repository_metadata_symlink_rejected(self):

        other = self.root / "other-git"
        other.mkdir()

        (self.development / ".git").symlink_to(
            other
        )

        result = status.inspect_repository(
            self.development
        )

        self.assertNotEqual(
            result["status"],
            "available",
        )

    def test_repository_ignores_inherited_git_directory(self):

        run = self.initialize_repository()

        commit = run("rev-parse", "HEAD")

        with patch.dict(
            os.environ,
            {
                "GIT_DIR": str(
                    self.root / "nonexistent"
                ),
                "GIT_WORK_TREE": str(self.root),
            },
        ):

            result = status.inspect_repository(
                self.development
            )

        self.assertEqual(
            result["commit"],
            commit,
        )

        self.assertEqual(
            result["branch"],
            "develop",
        )

    def test_repository_metadata_preserved(self):

        self.initialize_repository()

        metadata = self.development / ".git"

        def inventory():

            return {
                str(path.relative_to(metadata)): (
                    hashlib.sha256(
                        path.read_bytes()
                    ).hexdigest()
                )
                for path in metadata.rglob("*")
                if path.is_file()
            }

        before = inventory()

        status.inspect_repository(
            self.development
        )

        self.assertEqual(
            inventory(),
            before,
        )

    def test_configuration_read_once_per_application(self):

        self.write_config(
            self.valid_config()
        )

        with patch(
            f"{MODULE}.read_application_configuration",
            wraps=status.read_application_configuration,
        ) as reader:

            status.build_application_status(
                self.applications["development"],
                "development",
            )

            reader.assert_called_once_with(
                self.config
            )

    def test_invalid_environment_prevents_lock_inspection(self):

        self.write_config({
            "environment": "production",
            "locking": {"enabled": True},
        })

        with patch(
            f"{MODULE}.inspect_application_lock"
        ) as inspector:

            result = status.build_application_status(
                self.applications["development"],
                "development",
            )

            inspector.assert_not_called()

        self.assertEqual(
            result["locking"]["status"],
            "unknown",
        )

    def test_missing_lock_does_not_create_runtime(self):

        self.write_config(
            self.valid_config()
        )

        result = status.build_application_status(
            self.applications["development"],
            "development",
        )

        self.assertEqual(
            result["locking"]["status"],
            "missing",
        )

        self.assertFalse(
            (self.development / "runtime").exists()
        )

    def test_legacy_locking_remains_unknown(self):

        self.write_config({
            "environment": "development",
        })

        result = status.build_application_status(
            self.applications["development"],
            "development",
        )

        self.assertEqual(
            result["locking"],
            {
                "enabled": None,
                "path": None,
                "status": "unknown",
            },
        )

    def test_independent_status_does_not_read_crontab(self):

        with patch(
            f"{MODULE}.read_current_crontab"
        ) as reader:

            result = status.build_application_status(
                self.applications["development"],
                "development",
            )

            reader.assert_not_called()

        self.assertEqual(
            result["scheduler"]["schedule_status"],
            "unknown",
        )

    def test_complete_status_collection(self):

        self.initialize_applications()

        production_script = self.applications[
            "production"
        ]["scheduler_command"]

        development_script = self.applications[
            "development"
        ]["scheduler_command"]

        crontab = (
            f"*/5 * * * * {production_script}\n"
            f"*/15 * * * * {development_script}\n"
            f"@reboot {development_script}\n"
            "PRIVATE_VALUE=SYNTHETIC_SECRET\n"
        )

        with patch(
            f"{MODULE}.read_application_configuration",
            wraps=status.read_application_configuration,
        ) as reader:

            result = self.collect(crontab)

            self.assertEqual(
                reader.call_count,
                2,
            )

        self.assertEqual(
            result["configuration"],
            {
                "schema_version": 1,
                "status": "valid",
            },
        )

        self.assertEqual(
            result["maintenance"],
            {"status": "not_implemented"},
        )

        self.assertEqual(
            set(result["applications"]),
            {"production", "development"},
        )

        for environment, application in (
            result["applications"].items()
        ):

            self.assertEqual(
                set(application),
                {
                    "directory",
                    "configuration",
                    "python",
                    "repository",
                    "locking",
                    "scheduler",
                },
            )

            self.assertEqual(
                application["configuration"]["environment"],
                environment,
            )

            self.assertEqual(
                application["locking"]["status"],
                "missing",
            )

            self.assertEqual(
                application["scheduler"]["schedule_status"],
                "configured",
            )

        self.assertEqual(
            result["applications"]["production"][
                "scheduler"
            ]["matching_entries"],
            1,
        )

        self.assertEqual(
            result["applications"]["development"][
                "scheduler"
            ]["matching_entries"],
            2,
        )

        self.assertNotIn(
            "SYNTHETIC_SECRET",
            json.dumps(result),
        )

    def test_partial_status_collection(self):

        self.initialize_applications()

        self.config.unlink()

        result = self.collect(None)

        production = result["applications"][
            "production"
        ]

        development = result["applications"][
            "development"
        ]

        self.assertEqual(
            production["configuration"]["status"],
            "available",
        )

        self.assertEqual(
            development["configuration"]["status"],
            "missing",
        )

        self.assertEqual(
            development["locking"]["status"],
            "unknown",
        )

        self.assertEqual(
            production["scheduler"]["schedule_status"],
            "unknown",
        )

    def test_empty_crontab_collection(self):

        self.initialize_applications()

        result = self.collect("")

        for application in (
            result["applications"].values()
        ):

            self.assertEqual(
                application["scheduler"],
                {
                    "script_status": "available",
                    "schedule_status": "not_observed",
                    "matching_entries": 0,
                },
            )

    def test_invalid_maintenance_configuration(self):

        with patch(
            f"{MODULE}.platform.system",
            return_value="Linux",
        ), patch(
            f"{MODULE}.load_maintenance_configuration",
            side_effect=UtilityConfigurationError(
                "Synthetic configuration error"
            ),
        ), patch(
            f"{MODULE}.read_current_crontab"
        ) as reader:

            with self.assertRaises(
                UtilityConfigurationError
            ):

                status.collect_application_status()

            reader.assert_not_called()

    def test_unsupported_platform(self):

        with patch(
            f"{MODULE}.platform.system",
            return_value="Darwin",
        ), patch(
            f"{MODULE}.load_maintenance_configuration"
        ) as loader, patch(
            f"{MODULE}.read_current_crontab"
        ) as reader:

            with self.assertRaises(
                UnsupportedPlatformError
            ):

                status.collect_application_status()

            loader.assert_not_called()
            reader.assert_not_called()


if __name__ == "__main__":
    unittest.main()
