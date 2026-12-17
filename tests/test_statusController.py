"""Regression tests for the maintenance status command."""

import contextlib
import io
import json
import platform
import subprocess
import sys
import unittest

from unittest.mock import patch

from utilities.configuration import (
    UtilityConfigurationError,
)

from utilities.raspberrypi import maintenance

from utilities.raspberrypi.system_health import (
    UnsupportedPlatformError,
)


MODULE = "utilities.raspberrypi.maintenance"


class TestStatusController(unittest.TestCase):
    """Verify status dispatch and controller protocol."""

    def invoke(self, arguments):
        stdout = io.StringIO()
        stderr = io.StringIO()

        with contextlib.redirect_stdout(stdout):
            with contextlib.redirect_stderr(stderr):
                code = maintenance.main(arguments)

        self.assertEqual(stderr.getvalue(), "")

        lines = stdout.getvalue().splitlines()

        self.assertEqual(len(lines), 1)

        response = json.loads(lines[0])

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

        self.assertEqual(response["schema_version"], 1)

        return code, response

    def assert_error(
        self, code, response, expected_code, error_code
    ):
        self.assertEqual(code, expected_code)
        self.assertIs(response["success"], False)
        self.assertIsNone(response["data"])
        self.assertEqual(
            response["error"]["code"], error_code
        )

    def test_status_success(self):
        payload = {
            "configuration": {
                "schema_version": 1,
                "status": "valid",
            },
            "maintenance": {
                "status": "not_implemented",
            },
            "applications": {
                "production": {},
                "development": {},
            },
        }

        with patch(
            f"{MODULE}.collect_application_status",
            return_value=payload,
        ) as collector:
            code, response = self.invoke(["status"])

        collector.assert_called_once_with()

        self.assertEqual(code, 0)
        self.assertEqual(response["command"], "status")
        self.assertIs(response["success"], True)
        self.assertEqual(response["data"], payload)
        self.assertIsNone(response["error"])

    def test_partial_status_is_successful_inspection(self):
        payload = {
            "applications": {
                "production": {
                    "directory": {"status": "missing"},
                },
                "development": {
                    "directory": {"status": "available"},
                },
            },
        }

        with patch(
            f"{MODULE}.collect_application_status",
            return_value=payload,
        ):
            code, response = self.invoke(["status"])

        self.assertEqual(code, 0)
        self.assertIs(response["success"], True)
        self.assertEqual(response["data"], payload)

    def test_configuration_error(self):
        with patch(
            f"{MODULE}.collect_application_status",
            side_effect=UtilityConfigurationError(
                "SYNTHETIC_PRIVATE_CONFIG_VALUE"
            ),
        ):
            code, response = self.invoke(["status"])

        self.assert_error(
            code, response, 3, "CONFIGURATION_ERROR"
        )

        self.assertEqual(response["command"], "status")

        self.assertNotIn(
            "SYNTHETIC_PRIVATE_CONFIG_VALUE",
            json.dumps(response),
        )

    def test_unsupported_platform(self):
        with patch(
            f"{MODULE}.collect_application_status",
            side_effect=UnsupportedPlatformError(
                "Synthetic platform failure"
            ),
        ):
            code, response = self.invoke(["status"])

        self.assert_error(
            code, response, 4, "UNSUPPORTED_PLATFORM"
        )

        self.assertEqual(
            response["error"]["message"],
            "Linux is required for application status",
        )

    def test_operational_error(self):
        with patch(
            f"{MODULE}.collect_application_status",
            side_effect=RuntimeError(
                "SYNTHETIC_PRIVATE_OPERATIONAL_VALUE"
            ),
        ):
            code, response = self.invoke(["status"])

        self.assert_error(
            code, response, 1, "OPERATIONAL_ERROR"
        )

        self.assertNotIn(
            "SYNTHETIC_PRIVATE_OPERATIONAL_VALUE",
            json.dumps(response),
        )

    def test_arbitrary_configuration_path_rejected(self):
        with patch(
            f"{MODULE}.collect_application_status"
        ) as collector:
            code, response = self.invoke(
                ["status", "--config", "/tmp/example.json"]
            )

        collector.assert_not_called()

        self.assert_error(
            code, response, 2, "INVALID_ARGUMENTS"
        )

    def test_unexpected_status_arguments_rejected(self):
        arguments = (
            ["status", "production"],
            ["status", "--unknown"],
            ["status", "; echo unexpected"],
            ["status", "--con"],
        )

        with patch(
            f"{MODULE}.collect_application_status"
        ) as collector:
            for argument in arguments:
                with self.subTest(argument=argument):
                    code, response = self.invoke(argument)

                    self.assert_error(
                        code,
                        response,
                        2,
                        "INVALID_ARGUMENTS",
                    )

        collector.assert_not_called()

    def test_version_does_not_collect_status(self):
        with patch(
            f"{MODULE}.collect_application_status"
        ) as collector:
            code, response = self.invoke(["version"])

        collector.assert_not_called()

        self.assertEqual(code, 0)

        self.assertEqual(
            response["data"]["controller_version"],
            "0.2.0",
        )

        self.assertEqual(
            response["data"]["supported_commands"],
            ["version", "health", "status"],
        )

    def test_health_does_not_collect_status(self):
        with patch(
            f"{MODULE}.collect_application_status"
        ) as collector, patch(
            f"{MODULE}.collect_system_health",
            return_value={"collection_complete": True},
        ):
            code, response = self.invoke(["health"])

        collector.assert_not_called()

        self.assertEqual(code, 0)
        self.assertEqual(response["command"], "health")

    def test_status_does_not_collect_health(self):
        with patch(
            f"{MODULE}.collect_system_health"
        ) as health, patch(
            f"{MODULE}.collect_application_status",
            return_value={},
        ):
            code, response = self.invoke(["status"])

        health.assert_not_called()

        self.assertEqual(code, 0)
        self.assertEqual(response["command"], "status")

    def test_status_help(self):
        stdout = io.StringIO()
        stderr = io.StringIO()

        with patch(
            f"{MODULE}.collect_application_status"
        ) as collector:
            with contextlib.redirect_stdout(stdout):
                with contextlib.redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as error:
                        maintenance.main(["status", "--help"])

        collector.assert_not_called()

        self.assertEqual(error.exception.code, 0)
        self.assertEqual(stderr.getvalue(), "")
        self.assertIn("status", stdout.getvalue())

    @unittest.skipIf(
        platform.system() == "Linux",
        "Requires an unsupported operating system",
    )
    def test_actual_unsupported_platform(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                MODULE,
                "status",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )

        self.assertEqual(result.stderr, "")

        lines = result.stdout.splitlines()

        self.assertEqual(len(lines), 1)

        response = json.loads(lines[0])

        self.assert_error(
            result.returncode,
            response,
            4,
            "UNSUPPORTED_PLATFORM",
        )


if __name__ == "__main__":
    unittest.main()
