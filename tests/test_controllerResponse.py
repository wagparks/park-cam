"""Test the maintenance controller response protocol.

Response validation tests require no network access.
Integration tests execute the local maintenance controller.
"""

import json
import platform
import subprocess
import sys
import unittest

from copy import deepcopy
from pathlib import Path

from utilities.macos.controller_response import (
    RESPONSE_SCHEMA_VERSION,
    ControllerResponseError,
    validate_controller_response,
)

from utilities.macos.ssh_transport import (
    MAX_STDOUT_BYTES,
    SUPPORTED_COMMANDS,
    SSHResult,
)


PROJECT_DIRECTORY = Path(__file__).resolve().parents[1]


class TestControllerResponse(unittest.TestCase):
    """Validate controller response envelopes."""

    def setUp(self):
        self.response = {
            "schema_version": 1,
            "command": "version",
            "success": True,
            "timestamp": "2026-12-18T15:30:00Z",
            "data": {
                "controller_version": "0.2.0",
                "response_schema_version": 1,
                "python_version": "3.11.18",
                "platform": "Linux",
                "architecture": "aarch64",
                "supported_commands": [
                    "version",
                    "health",
                    "status",
                ],
            },
            "error": None,
        }

    def encode(self, response):
        return (
            json.dumps(response) + "\n"
        ).encode("utf-8")

    def validate(
        self,
        response=None,
        *,
        command="version",
        returncode=0,
        stderr=b"",
    ):
        if response is None:
            response = self.response

        return validate_controller_response(
            SSHResult(
                returncode,
                self.encode(response),
                stderr,
            ),
            command,
        )

    def failure(
        self,
        code="OPERATIONAL_ERROR",
        message="Controller operation failed",
    ):
        response = deepcopy(self.response)

        response.update({
            "success": False,
            "data": None,
            "error": {
                "code": code,
                "message": message,
            },
        })

        return response

    def assert_invalid_output(self, stdout):
        with self.assertRaises(
            ControllerResponseError
        ):
            validate_controller_response(
                SSHResult(0, stdout, b""),
                "version",
            )

    def assert_invalid_field(self, key, value):
        response = deepcopy(self.response)
        response[key] = value

        with self.assertRaises(
            ControllerResponseError
        ):
            self.validate(response)

    def test_response_schema_version(self):
        self.assertEqual(
            RESPONSE_SCHEMA_VERSION, 1
        )

    def test_valid_version_response(self):
        self.assertEqual(
            self.validate(),
            self.response,
        )

    def test_valid_health_response(self):
        self.response["command"] = "health"
        self.response["data"] = {
            "system": {"available": True}
        }

        self.assertEqual(
            self.validate(command="health"),
            self.response,
        )

    def test_valid_status_response(self):
        self.response["command"] = "status"
        self.response["data"] = {
            "applications": {
                "production": {},
                "development": {},
            },
            "maintenance": {
                "status": "not_implemented"
            },
        }

        self.assertEqual(
            self.validate(command="status"),
            self.response,
        )

    def test_all_supported_commands(self):
        for command in SUPPORTED_COMMANDS:
            with self.subTest(command=command):
                self.response["command"] = command

                self.assertEqual(
                    self.validate(command=command),
                    self.response,
                )

    def test_empty_success_data_accepted(self):
        self.response["data"] = {}

        self.assertEqual(
            self.validate()["data"], {}
        )

    def test_nested_data_preserved(self):
        self.response["data"] = {
            "values": [
                None,
                True,
                False,
                42,
                -17,
                1.25,
                "example",
                {"nested": [1, 2, 3]},
            ]
        }

        self.assertEqual(
            self.validate(),
            self.response,
        )

    def test_unicode_data_preserved(self):
        self.response["data"] = {
            "description": "Temperature: 30°C"
        }

        self.assertEqual(
            self.validate(),
            self.response,
        )

    def test_input_response_unchanged(self):
        original = deepcopy(self.response)

        self.validate()

        self.assertEqual(
            self.response, original
        )

    def test_unsupported_requested_commands(self):
        for command in (
            None, True, 1, [], {},
            "", "reboot", "enter", "VERSION",
        ):
            with self.subTest(command=command):
                with self.assertRaises(
                    ControllerResponseError
                ):
                    self.validate(command=command)

    def test_invalid_transport_result(self):
        for result in (
            None, {}, [], True, b"{}",
        ):
            with self.subTest(result=result):
                with self.assertRaises(
                    ControllerResponseError
                ):
                    validate_controller_response(
                        result, "version"
                    )

    def test_invalid_exit_code_types(self):
        for code in (
            True, False, None, "0", 0.0, [],
        ):
            with self.subTest(code=code):
                with self.assertRaises(
                    ControllerResponseError
                ):
                    self.validate(returncode=code)

    def test_invalid_stdout_types(self):
        for stdout in (
            None, "", "{}", [], bytearray(b"{}"),
        ):
            with self.subTest(stdout=stdout):
                self.assert_invalid_output(stdout)

    def test_empty_stdout(self):
        self.assert_invalid_output(b"")

    def test_invalid_utf8(self):
        self.assert_invalid_output(b"\xff\n")

    def test_invalid_json(self):
        for stdout in (
            b"not JSON\n",
            b"{\n",
            b'{"value":}\n',
            b'{"value": 1,}\n',
            b"{}\x00\n",
        ):
            with self.subTest(stdout=stdout):
                self.assert_invalid_output(stdout)

    def test_missing_final_newline(self):
        self.assert_invalid_output(
            self.encode(self.response).rstrip(b"\n")
        )

    def test_multiple_response_lines(self):
        stdout = self.encode(self.response)

        self.assert_invalid_output(
            stdout + stdout
        )

    def test_additional_blank_line(self):
        self.assert_invalid_output(
            self.encode(self.response) + b"\n"
        )

    def test_carriage_return_rejected(self):
        self.assert_invalid_output(
            self.encode(self.response).replace(
                b"\n", b"\r\n"
            )
        )

    def test_pretty_printed_json_rejected(self):
        stdout = (
            json.dumps(self.response, indent=2)
            + "\n"
        ).encode("utf-8")

        self.assert_invalid_output(stdout)

    def test_remote_banner_rejected(self):
        self.assert_invalid_output(
            b"Welcome to the server\n"
            + self.encode(self.response)
        )

    def test_duplicate_envelope_keys(self):
        self.assert_invalid_output(
            b'{"schema_version":1,'
            b'"schema_version":2}\n'
        )

    def test_duplicate_nested_keys(self):
        self.assert_invalid_output(
            b'{"data":{"nested":'
            b'{"value":1,"value":2}}}\n'
        )

    def test_nonstandard_numeric_constants(self):
        for constant in (
            b"NaN",
            b"Infinity",
            b"-Infinity",
        ):
            with self.subTest(constant=constant):
                self.assert_invalid_output(
                    b'{"data":' + constant + b"}\n"
                )

    def test_float_overflow_rejected(self):
        for value in (
            b"1e9999",
            b"-1e9999",
        ):
            with self.subTest(value=value):
                self.assert_invalid_output(
                    b'{"data":' + value + b"}\n"
                )

    def test_finite_float_accepted(self):
        self.response["data"] = {
            "measurement": 1.25e100
        }

        self.assertEqual(
            self.validate(),
            self.response,
        )

    def test_excessive_json_nesting(self):
        stdout = (
            b"[" * 10000
            + b"0"
            + b"]" * 10000
            + b"\n"
        )

        self.assert_invalid_output(stdout)

    def test_non_object_response(self):
        for stdout in (
            b"[]\n",
            b"null\n",
            b"true\n",
            b"42\n",
            b'"response"\n',
        ):
            with self.subTest(stdout=stdout):
                self.assert_invalid_output(stdout)

    def test_exact_response_size_limit(self):
        self.response["data"] = {
            "value": ""
        }

        overhead = len(
            self.encode(self.response)
        )

        self.response["data"]["value"] = (
            "x" * (MAX_STDOUT_BYTES - overhead)
        )

        self.assertEqual(
            len(self.encode(self.response)),
            MAX_STDOUT_BYTES,
        )

        self.assertEqual(
            self.validate(),
            self.response,
        )

    def test_response_size_limit_exceeded(self):
        self.assert_invalid_output(
            b"x" * (MAX_STDOUT_BYTES + 1)
        )

    def test_missing_envelope_fields(self):
        for key in self.response:
            with self.subTest(key=key):
                response = deepcopy(self.response)
                del response[key]

                with self.assertRaises(
                    ControllerResponseError
                ):
                    self.validate(response)

    def test_unexpected_envelope_fields(self):
        self.response["unexpected"] = True

        with self.assertRaises(
            ControllerResponseError
        ):
            self.validate()

    def test_invalid_schema_versions(self):
        for version in (
            None, True, False, 0, 2, -1,
            "1", 1.0,
        ):
            with self.subTest(version=version):
                self.assert_invalid_field(
                    "schema_version", version
                )

    def test_response_command_mismatch(self):
        for command in (
            "health", "status", "VERSION",
            None, True, [],
        ):
            with self.subTest(command=command):
                self.assert_invalid_field(
                    "command", command
                )

    def test_invalid_success_flags(self):
        for value in (
            None, 0, 1, "true", [], {},
        ):
            with self.subTest(value=value):
                self.assert_invalid_field(
                    "success", value
                )

    def test_valid_leap_day_timestamp(self):
        self.response["timestamp"] = (
            "2028-02-29T23:59:59Z"
        )

        self.assertEqual(
            self.validate(),
            self.response,
        )

    def test_invalid_timestamp_formats(self):
        for value in (
            None,
            123,
            "",
            "2026-12-18",
            "2026-12-18T15:30:00",
            "2026-12-18T15:30:00+00:00",
            "2026-12-18T15:30:00.123Z",
            "2026-12-18t15:30:00z",
            "2026-1-1T01:02:03Z",
            "2026-12-18T15:30:00Z ",
        ):
            with self.subTest(value=value):
                self.assert_invalid_field(
                    "timestamp", value
                )

    def test_invalid_calendar_timestamps(self):
        for value in (
            "0000-01-01T00:00:00Z",
            "2026-02-29T12:00:00Z",
            "2026-02-30T12:00:00Z",
            "2026-13-01T12:00:00Z",
            "2026-12-00T12:00:00Z",
            "2026-12-18T24:00:00Z",
            "2026-12-18T12:60:00Z",
            "2026-12-18T12:00:60Z",
        ):
            with self.subTest(value=value):
                self.assert_invalid_field(
                    "timestamp", value
                )

    def test_invalid_success_data(self):
        for value in (
            None, [], True, 1, "data",
        ):
            with self.subTest(value=value):
                self.assert_invalid_field(
                    "data", value
                )

    def test_success_cannot_contain_error(self):
        for value in (
            {},
            [],
            False,
            "error",
            {
                "code": "OPERATIONAL_ERROR",
                "message": "Failure",
            },
        ):
            with self.subTest(value=value):
                self.assert_invalid_field(
                    "error", value
                )

    def test_success_requires_zero_exit_code(self):
        for code in (
            -9, 1, 2, 3, 4, 5, 127, 255,
        ):
            with self.subTest(code=code):
                with self.assertRaises(
                    ControllerResponseError
                ):
                    self.validate(returncode=code)

    def test_valid_controller_failures(self):
        for returncode, code in (
            (1, "OPERATIONAL_ERROR"),
            (2, "INVALID_ARGUMENTS"),
            (2, "UNSUPPORTED_COMMAND"),
            (3, "CONFIGURATION_ERROR"),
            (4, "UNSUPPORTED_PLATFORM"),
            (5, "SAFETY_RESTRICTION"),
        ):
            with self.subTest(code=code):
                response = self.failure(code)

                self.assertEqual(
                    self.validate(
                        response,
                        returncode=returncode,
                    ),
                    response,
                )

    def test_failure_requires_nonzero_exit_code(self):
        with self.assertRaises(
            ControllerResponseError
        ):
            self.validate(
                self.failure(),
                returncode=0,
            )

    def test_unknown_failure_exit_codes(self):
        for code in (
            -9, 6, 126, 127, 255,
        ):
            with self.subTest(code=code):
                with self.assertRaises(
                    ControllerResponseError
                ):
                    self.validate(
                        self.failure(),
                        returncode=code,
                    )

    def test_error_code_exit_code_mismatch(self):
        for code in (2, 3, 4, 5):
            with self.subTest(code=code):
                with self.assertRaises(
                    ControllerResponseError
                ):
                    self.validate(
                        self.failure(),
                        returncode=code,
                    )

    def test_unknown_controller_error_code(self):
        with self.assertRaises(
            ControllerResponseError
        ):
            self.validate(
                self.failure("UNKNOWN_ERROR"),
                returncode=1,
            )

    def test_invalid_error_code_types(self):
        for code in (
            None, True, 1, [], {},
        ):
            with self.subTest(code=code):
                with self.assertRaises(
                    ControllerResponseError
                ):
                    self.validate(
                        self.failure(code),
                        returncode=1,
                    )

    def test_failed_response_cannot_contain_data(self):
        for data in (
            {}, [], False, 0, "data",
        ):
            with self.subTest(data=data):
                response = self.failure()
                response["data"] = data

                with self.assertRaises(
                    ControllerResponseError
                ):
                    self.validate(
                        response,
                        returncode=1,
                    )

    def test_invalid_error_objects(self):
        for error in (
            None,
            [],
            {},
            True,
            "error",
            {"code": "OPERATIONAL_ERROR"},
            {"message": "Failure"},
            {
                "code": "OPERATIONAL_ERROR",
                "message": "Failure",
                "unexpected": True,
            },
        ):
            with self.subTest(error=error):
                response = self.failure()
                response["error"] = error

                with self.assertRaises(
                    ControllerResponseError
                ):
                    self.validate(
                        response,
                        returncode=1,
                    )

    def test_invalid_error_messages(self):
        for message in (
            None,
            True,
            1,
            [],
            {},
            "",
            " ",
            "line\nbreak",
            "line\rbreak",
            "tab\tcharacter",
            "\x1b[31m",
            "\x00",
            "x" * 1025,
        ):
            with self.subTest(message=message):
                with self.assertRaises(
                    ControllerResponseError
                ):
                    self.validate(
                        self.failure(message=message),
                        returncode=1,
                    )

    def test_maximum_error_message_length(self):
        response = self.failure(
            message="x" * 1024
        )

        self.assertEqual(
            self.validate(
                response,
                returncode=1,
            ),
            response,
        )

    def test_unexpected_stderr(self):
        for stderr in (
            b"warning",
            b"\n",
            b" ",
            b"\xff",
            None,
            "",
        ):
            with self.subTest(stderr=stderr):
                with self.assertRaises(
                    ControllerResponseError
                ):
                    self.validate(stderr=stderr)

    def test_stderr_diagnostics_not_exposed(self):
        marker = b"private diagnostic marker"

        with self.assertRaises(
            ControllerResponseError
        ) as captured:
            self.validate(stderr=marker)

        self.assertNotIn(
            marker.decode(),
            str(captured.exception),
        )

    def test_invalid_json_content_not_exposed(self):
        marker = b"private invalid response marker"

        with self.assertRaises(
            ControllerResponseError
        ) as captured:
            validate_controller_response(
                SSHResult(
                    0,
                    marker + b"\n",
                    b"",
                ),
                "version",
            )

        self.assertNotIn(
            marker.decode(),
            str(captured.exception),
        )


class TestLocalControllerCompatibility(unittest.TestCase):
    """Validate actual controller responses locally."""

    def execute_controller(self, command):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "utilities.raspberrypi.maintenance",
                command,
            ],
            cwd=PROJECT_DIRECTORY,
            capture_output=True,
            timeout=10,
            check=False,
        )

        response = validate_controller_response(
            SSHResult(
                result.returncode,
                result.stdout,
                result.stderr,
            ),
            command,
        )

        return result, response

    def test_actual_controller_version(self):
        result, response = (
            self.execute_controller("version")
        )

        self.assertEqual(
            result.returncode, 0
        )

        self.assertIs(
            response["success"], True
        )

        self.assertEqual(
            response["data"][
                "response_schema_version"
            ],
            RESPONSE_SCHEMA_VERSION,
        )

        self.assertEqual(
            response["data"]["platform"],
            platform.system(),
        )

        self.assertTrue(
            set(SUPPORTED_COMMANDS).issubset(
                response["data"][
                    "supported_commands"
                ]
            )
        )

    @unittest.skipUnless(
        platform.system() == "Darwin",
        "Requires macOS controller execution",
    )
    def test_actual_controller_health_on_macos(self):

        result, response = (
            self.execute_controller("health")
        )

        self.assertEqual(
            result.returncode, 4
        )

        self.assertIs(
            response["success"], False
        )

        self.assertEqual(
            response["error"]["code"],
            "UNSUPPORTED_PLATFORM",
        )

    @unittest.skipUnless(
        platform.system() == "Darwin",
        "Requires macOS controller execution",
    )
    def test_actual_controller_status_on_macos(self):

        result, response = (
            self.execute_controller("status")
        )

        self.assertEqual(
            result.returncode, 4
        )

        self.assertIs(
            response["success"], False
        )

        self.assertEqual(
            response["error"]["code"],
            "UNSUPPORTED_PLATFORM",
        )


if __name__ == "__main__":
    unittest.main()
