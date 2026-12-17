"""Regression tests for the Raspberry Pi maintenance controller."""

import contextlib
import io
import json
import platform
import subprocess
import sys
import unittest

from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from utilities.raspberrypi import maintenance


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


class TestMaintenanceController(unittest.TestCase):
    """Validate the controller protocol and command dispatch."""

    def invoke(self, arguments):
        """Invoke the controller and capture its JSON response."""

        stdout = io.StringIO()
        stderr = io.StringIO()

        with (
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            exit_code = maintenance.main(arguments)

        self.assertEqual(stderr.getvalue(), "")
        self.assertEqual(len(stdout.getvalue().splitlines()), 1)

        return exit_code, json.loads(stdout.getvalue())

    def assert_response(self, response, command, success):
        """Validate the common response contract."""

        self.assertEqual(
            set(response),
            {
                "schema_version",
                "command",
                "success",
                "timestamp",
                "data",
                "error",
            },
        )

        self.assertIs(type(response["schema_version"]), int)
        self.assertEqual(response["schema_version"], 1)
        self.assertEqual(response["command"], command)
        self.assertIs(response["success"], success)

        self.assertTrue(response["timestamp"].endswith("Z"))

        timestamp = datetime.fromisoformat(
            response["timestamp"]
        )

        self.assertEqual(
            timestamp.utcoffset(),
            timedelta(0),
        )

        if success:
            self.assertIsNone(response["error"])
        else:
            self.assertIsNone(response["data"])

            self.assertEqual(
                set(response["error"]),
                {"code", "message"},
            )

    def assert_invalid_arguments(self, arguments):
        """Validate rejected arguments and dispatch isolation."""

        with (
            patch.object(
                maintenance, "collect_system_health"
            ) as collector,
            patch.object(
                maintenance, "version_command"
            ) as version,
        ):
            code, response = self.invoke(arguments)

        collector.assert_not_called()
        version.assert_not_called()

        self.assertEqual(code, 2)
        self.assert_response(response, None, False)

        self.assertEqual(
            response["error"]["code"],
            "INVALID_ARGUMENTS",
        )

    def health_data(self, *, complete=True):
        """Provide representative Linux health information."""

        return {
            "hostname": "test-pi",
            "platform": "Linux",
            "kernel_version": "test-kernel",
            "architecture": "aarch64",
            "metrics": {
                "uptime_seconds": 86400,
                "load_average": {
                    "one_minute": 0.25,
                    "five_minutes": 0.20,
                    "fifteen_minutes": 0.15,
                },
                "memory": {
                    "total_bytes": 4096000,
                    "available_bytes": 3072000,
                    "used_bytes": 1024000,
                    "used_percent": 25.0,
                },
                "root_filesystem": {
                    "total_bytes": 10000000,
                    "used_bytes": 4000000,
                    "free_bytes": 6000000,
                    "used_percent": 40.0,
                },
                "thermal_zone0_celsius": (
                    30.5 if complete else None
                ),
            },
            "unavailable_metrics": (
                [] if complete
                else ["thermal_zone0_celsius"]
            ),
            "collection_complete": complete,
        }

    def test_utc_timestamp(self):
        timestamp = maintenance.utc_timestamp()

        self.assertTrue(timestamp.endswith("Z"))

        parsed = datetime.fromisoformat(timestamp)

        self.assertEqual(
            parsed.utcoffset(),
            timedelta(0),
        )

        self.assertEqual(parsed.microsecond, 0)

    def test_success_response_contract(self):
        data = {"example": True}

        response = maintenance.build_response(
            "version",
            data=data,
        )

        self.assert_response(response, "version", True)
        self.assertEqual(response["data"], data)

    def test_error_response_contract(self):
        error = {
            "code": "TEST_ERROR",
            "message": "Test failure",
        }

        response = maintenance.build_response(
            "health",
            data={"must_not_be_returned": True},
            error=error,
        )

        self.assert_response(response, "health", False)
        self.assertEqual(response["error"], error)

    def test_write_response(self):
        stream = io.StringIO()

        response = maintenance.build_response(
            "version",
            data={"example": "test"},
        )

        maintenance.write_response(
            response,
            stream=stream,
        )

        output = stream.getvalue()

        self.assertTrue(output.endswith("\n"))
        self.assertEqual(len(output.splitlines()), 1)
        self.assertEqual(json.loads(output), response)

    def test_write_response_rejects_nonfinite_values(self):
        stream = io.StringIO()

        for value in (
            float("nan"),
            float("inf"),
            float("-inf"),
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    maintenance.write_response(
                        {"value": value},
                        stream=stream,
                    )

        self.assertEqual(stream.getvalue(), "")

    def test_version_command(self):
        code, response = self.invoke(["version"])

        self.assertEqual(code, 0)
        self.assert_response(response, "version", True)

        data = response["data"]

        self.assertEqual(
            data["controller_version"],
            maintenance.CONTROLLER_VERSION,
        )

        self.assertEqual(
            data["response_schema_version"],
            1,
        )

        self.assertEqual(
            data["python_version"],
            platform.python_version(),
        )

        self.assertEqual(
            data["platform"],
            platform.system(),
        )

        self.assertEqual(
            data["architecture"],
            platform.machine(),
        )

        self.assertEqual(
            data["supported_commands"],
            ["version", "health"],
        )

    def test_version_does_not_collect_health(self):
        with patch.object(
            maintenance, "collect_system_health"
        ) as collector:
            code, response = self.invoke(["version"])

        collector.assert_not_called()

        self.assertEqual(code, 0)
        self.assert_response(response, "version", True)

    def test_version_operational_failure(self):
        with patch.object(
            maintenance,
            "version_command",
            side_effect=RuntimeError(
                "PRIVATE_VERSION_EXCEPTION"
            ),
        ):
            code, response = self.invoke(["version"])

        self.assertEqual(code, 1)
        self.assert_response(response, "version", False)

        self.assertEqual(
            response["error"]["code"],
            "OPERATIONAL_ERROR",
        )

        self.assertNotIn(
            "PRIVATE_VERSION_EXCEPTION",
            json.dumps(response),
        )

    def test_complete_health_response(self):
        expected = self.health_data()

        with patch.object(
            maintenance,
            "collect_system_health",
            return_value=expected,
        ) as collector:
            code, response = self.invoke(["health"])

        collector.assert_called_once_with()

        self.assertEqual(code, 0)
        self.assert_response(response, "health", True)
        self.assertEqual(response["data"], expected)

    def test_partial_health_response(self):
        expected = self.health_data(complete=False)

        with patch.object(
            maintenance,
            "collect_system_health",
            return_value=expected,
        ):
            code, response = self.invoke(["health"])

        self.assertEqual(code, 0)
        self.assert_response(response, "health", True)
        self.assertEqual(response["data"], expected)

        self.assertIs(
            response["data"]["collection_complete"],
            False,
        )

    def test_health_operational_failure(self):
        with patch.object(
            maintenance,
            "collect_system_health",
            side_effect=RuntimeError(
                "PRIVATE_HEALTH_EXCEPTION"
            ),
        ):
            code, response = self.invoke(["health"])

        self.assertEqual(code, 1)
        self.assert_response(response, "health", False)

        self.assertEqual(
            response["error"]["code"],
            "OPERATIONAL_ERROR",
        )

        self.assertNotIn(
            "PRIVATE_HEALTH_EXCEPTION",
            json.dumps(response),
        )

    def test_unsupported_platform_failure(self):
        with patch.object(
            maintenance,
            "collect_system_health",
            side_effect=maintenance.UnsupportedPlatformError(
                "PRIVATE_PLATFORM_EXCEPTION"
            ),
        ):
            code, response = self.invoke(["health"])

        self.assertEqual(code, 4)
        self.assert_response(response, "health", False)

        self.assertEqual(
            response["error"]["code"],
            "UNSUPPORTED_PLATFORM",
        )

        self.assertNotIn(
            "PRIVATE_PLATFORM_EXCEPTION",
            json.dumps(response),
        )

    def test_missing_command(self):
        self.assert_invalid_arguments([])

    def test_unknown_command(self):
        self.assert_invalid_arguments(["unknown"])

    def test_unknown_version_argument(self):
        self.assert_invalid_arguments(
            ["version", "--unknown"]
        )

    def test_unknown_health_argument(self):
        self.assert_invalid_arguments(
            ["health", "--unknown"]
        )

    def test_unimplemented_commands_rejected(self):
        for command in (
            "status",
            "validate",
            "enter",
            "extend",
            "exit",
            "recover",
        ):
            with self.subTest(command=command):
                self.assert_invalid_arguments([command])

    def test_shell_metacharacters_rejected(self):
        for command in (
            "health; reboot",
            "$(reboot)",
            "health && reboot",
        ):
            with self.subTest(command=command):
                self.assert_invalid_arguments([command])

    def test_help_output(self):
        stdout = io.StringIO()
        stderr = io.StringIO()

        with (
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
            self.assertRaises(SystemExit) as result,
        ):
            maintenance.main(["--help"])

        self.assertEqual(result.exception.code, 0)
        self.assertEqual(stderr.getvalue(), "")
        self.assertIn("version", stdout.getvalue())
        self.assertIn("health", stdout.getvalue())

    def test_module_entry_point(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "utilities.raspberrypi.maintenance",
                "version",
            ],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
            timeout=10,
        )

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        self.assertEqual(
            len(result.stdout.splitlines()),
            1,
        )

        self.assert_response(
            json.loads(result.stdout),
            "version",
            True,
        )

    @unittest.skipIf(
        platform.system() == "Linux",
        "Unsupported platform test requires non-Linux",
    )
    def test_actual_unsupported_platform(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "utilities.raspberrypi.maintenance",
                "health",
            ],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
            timeout=10,
        )

        self.assertEqual(result.returncode, 4)
        self.assertEqual(result.stderr, "")
        self.assertEqual(
            len(result.stdout.splitlines()),
            1,
        )

        response = json.loads(result.stdout)

        self.assert_response(response, "health", False)

        self.assertEqual(
            response["error"]["code"],
            "UNSUPPORTED_PLATFORM",
        )


if __name__ == "__main__":
    unittest.main()
