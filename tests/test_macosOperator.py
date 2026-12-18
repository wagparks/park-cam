"""Test the macOS maintenance operator interface.

All SSH execution is mocked. Actual configuration tests
use isolated temporary files and never access the private
operator configuration.
"""

import io
import json
import re
import subprocess
import sys
import tempfile
import unittest

from contextlib import (
    redirect_stdout,
    redirect_stderr,
)

from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from utilities.configuration import (
    UtilityConfigurationError,
)

from utilities.macos.operator import (
    DEFAULT_CONFIG_PATH,
    OPERATOR_VERSION,
    OPERATOR_ERROR_SCHEMA_VERSION,
    main,
)

from utilities.macos.ssh_transport import (
    SUPPORTED_COMMANDS,
    SSHResult,
    SSHTransportError,
)

from utilities.macos.controller_response import (
    ControllerResponseError,
)


MODULE = "utilities.macos.operator"

PROJECT_DIRECTORY = Path(__file__).resolve().parents[1]

EXAMPLE_CONFIG = (
    PROJECT_DIRECTORY
    / "utilities"
    / "macos"
    / "config"
    / "config.example.json"
)

PRIVATE_MARKER = "private diagnostic marker"


class OperatorTestCase(unittest.TestCase):
    """Provide isolated operator test helpers."""

    def setUp(self):
        self.config = json.loads(
            EXAMPLE_CONFIG.read_text(
                encoding="utf-8"
            )
        )

    def response(
        self,
        command="version",
        *,
        success=True,
        code=None,
    ):
        return {
            "schema_version": 1,
            "command": command,
            "success": success,
            "timestamp": "2026-12-18T15:37:00Z",
            "data": {
                "example": True
            } if success else None,
            "error": None if success else {
                "code": code,
                "message": "Controller operation failed",
            },
        }

    def encode(self, response):
        return (
            json.dumps(response) + "\n"
        ).encode("utf-8")

    def transport_result(
        self,
        command="version",
        *,
        returncode=0,
        code=None,
    ):
        return SSHResult(
            returncode,
            self.encode(
                self.response(
                    command,
                    success=returncode == 0,
                    code=code,
                )
            ),
            b"",
        )

    def invoke(self, arguments):
        stdout = io.StringIO()
        stderr = io.StringIO()

        with redirect_stdout(stdout):
            with redirect_stderr(stderr):
                returncode = main(arguments)

        return (
            returncode,
            stdout.getvalue(),
            stderr.getvalue(),
        )

    def invoke_mocked(
        self,
        arguments,
        result,
    ):
        with patch(
            MODULE + ".load_operator_configuration",
            return_value=self.config,
        ) as loader:

            with patch(
                MODULE + ".execute_ssh",
                return_value=result,
            ) as transport:

                output = self.invoke(arguments)

        return output, loader, transport

    def assert_remote_response(
        self,
        output,
        expected_exit,
        expected_response,
    ):
        returncode, stdout, stderr = output

        self.assertEqual(
            returncode, expected_exit
        )

        self.assertEqual(stderr, "")

        self.assertEqual(
            stdout.count("\n"), 1
        )

        self.assertEqual(
            json.loads(stdout),
            expected_response,
        )

    def assert_local_error(
        self,
        output,
        expected_exit,
        expected_code,
        expected_command,
    ):
        returncode, stdout, stderr = output

        self.assertEqual(
            returncode, expected_exit
        )

        self.assertEqual(stdout, "")

        self.assertEqual(
            stderr.count("\n"), 1
        )

        response = json.loads(stderr)

        self.assertEqual(
            set(response),
            {
                "operator_schema_version",
                "operator_version",
                "source",
                "command",
                "success",
                "timestamp",
                "error",
            },
        )

        self.assertEqual(
            response["source"],
            "macos_operator",
        )

        self.assertEqual(
            response["operator_schema_version"],
            OPERATOR_ERROR_SCHEMA_VERSION,
        )

        self.assertEqual(
            response["operator_version"],
            OPERATOR_VERSION,
        )

        self.assertIs(
            response["success"], False
        )

        self.assertEqual(
            response["command"],
            expected_command,
        )

        self.assertRegex(
            response["timestamp"],
            r"^[0-9]{4}-[0-9]{2}-[0-9]{2}"
            r"T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$",
        )

        self.assertEqual(
            set(response["error"]),
            {"code", "message"},
        )

        self.assertEqual(
            response["error"]["code"],
            expected_code,
        )

        self.assertTrue(
            response["error"]["message"]
        )

        self.assertNotIn(
            PRIVATE_MARKER,
            stderr,
        )

        return response


class TestOperatorCommands(OperatorTestCase):
    """Test successful and unsuccessful remote commands."""

    def test_operator_version_defined(self):
        self.assertRegex(
            OPERATOR_VERSION,
            r"^[0-9]+\.[0-9]+\.[0-9]+$",
        )

    def test_operator_error_schema_version(self):
        self.assertEqual(
            OPERATOR_ERROR_SCHEMA_VERSION, 1
        )

    def test_version_command(self):
        output, _, transport = self.invoke_mocked(
            ["version"],
            self.transport_result("version"),
        )

        self.assert_remote_response(
            output, 0, self.response("version")
        )

        transport.assert_called_once_with(
            self.config, "version"
        )

    def test_health_command(self):
        output, _, transport = self.invoke_mocked(
            ["health"],
            self.transport_result("health"),
        )

        self.assert_remote_response(
            output, 0, self.response("health")
        )

        transport.assert_called_once_with(
            self.config, "health"
        )

    def test_status_command(self):
        output, _, transport = self.invoke_mocked(
            ["status"],
            self.transport_result("status"),
        )

        self.assert_remote_response(
            output, 0, self.response("status")
        )

        transport.assert_called_once_with(
            self.config, "status"
        )

    def test_default_private_configuration(self):
        output, loader, _ = self.invoke_mocked(
            ["version"],
            self.transport_result(),
        )

        self.assertEqual(output[0], 0)

        loader.assert_called_once_with(
            DEFAULT_CONFIG_PATH,
            private=True,
        )

    def test_alternate_private_configuration(self):
        path = "/example/private/operator.json"

        output, loader, _ = self.invoke_mocked(
            ["--config", path, "version"],
            self.transport_result(),
        )

        self.assertEqual(output[0], 0)

        loader.assert_called_once_with(
            path, private=True
        )

    def test_configuration_option_after_command(self):
        path = "/example/private/operator.json"

        output, loader, _ = self.invoke_mocked(
            ["version", "--config", path],
            self.transport_result(),
        )

        self.assertEqual(output[0], 0)

        loader.assert_called_once_with(
            path, private=True
        )

    def test_configuration_not_modified(self):
        original = deepcopy(self.config)

        output, _, _ = self.invoke_mocked(
            ["version"],
            self.transport_result(),
        )

        self.assertEqual(output[0], 0)

        self.assertEqual(
            self.config, original
        )

    def test_nested_response_data_preserved(self):
        response = self.response("status")

        response["data"] = {
            "applications": {
                "production": {
                    "locking": {
                        "status": "unknown"
                    }
                },
                "development": {
                    "repository": {
                        "branch": "develop"
                    }
                },
            },
            "maintenance": {
                "status": "not_implemented"
            },
        }

        output, _, _ = self.invoke_mocked(
            ["status"],
            SSHResult(
                0, self.encode(response), b""
            ),
        )

        self.assert_remote_response(
            output, 0, response
        )

    def test_unicode_response_is_ascii_safe(self):
        response = self.response("health")

        response["data"] = {
            "temperature": "30°C",
            "description": "Example \u2603",
        }

        output, _, _ = self.invoke_mocked(
            ["health"],
            SSHResult(
                0, self.encode(response), b""
            ),
        )

        self.assert_remote_response(
            output, 0, response
        )

        self.assertTrue(
            output[1].isascii()
        )

    def test_remote_operational_error(self):
        self.check_remote_failure(
            1, "OPERATIONAL_ERROR"
        )

    def test_remote_invalid_arguments(self):
        self.check_remote_failure(
            2, "INVALID_ARGUMENTS"
        )

    def test_remote_unsupported_command(self):
        self.check_remote_failure(
            2, "UNSUPPORTED_COMMAND"
        )

    def test_remote_configuration_error(self):
        self.check_remote_failure(
            3, "CONFIGURATION_ERROR"
        )

    def test_remote_unsupported_platform(self):
        self.check_remote_failure(
            4, "UNSUPPORTED_PLATFORM"
        )

    def test_remote_safety_restriction(self):
        self.check_remote_failure(
            5, "SAFETY_RESTRICTION"
        )

    def check_remote_failure(
        self, returncode, code
    ):
        output, _, transport = self.invoke_mocked(
            ["status"],
            self.transport_result(
                "status",
                returncode=returncode,
                code=code,
            ),
        )

        self.assert_remote_response(
            output,
            returncode,
            self.response(
                "status",
                success=False,
                code=code,
            ),
        )

        transport.assert_called_once()


class TestOperatorLocalErrors(OperatorTestCase):
    """Test local error classification and sanitization."""

    def test_local_configuration_error(self):
        with patch(
            MODULE + ".load_operator_configuration",
            side_effect=UtilityConfigurationError(
                PRIVATE_MARKER
            ),
        ):

            with patch(
                MODULE + ".execute_ssh"
            ) as transport:

                output = self.invoke(["version"])

        self.assert_local_error(
            output,
            10,
            "LOCAL_CONFIGURATION_ERROR",
            "version",
        )

        transport.assert_not_called()

    def check_transport_exception(
        self,
        exception,
        expected_exit,
        expected_code,
    ):
        with patch(
            MODULE + ".load_operator_configuration",
            return_value=self.config,
        ):

            with patch(
                MODULE + ".execute_ssh",
                side_effect=exception,
            ) as transport:

                output = self.invoke(["health"])

        self.assert_local_error(
            output,
            expected_exit,
            expected_code,
            "health",
        )

        transport.assert_called_once()

    def test_ssh_transport_error(self):
        self.check_transport_exception(
            SSHTransportError(PRIVATE_MARKER),
            11,
            "SSH_TRANSPORT_ERROR",
        )

    def test_unexpected_local_error(self):
        self.check_transport_exception(
            RuntimeError(PRIVATE_MARKER),
            13,
            "LOCAL_OPERATIONAL_ERROR",
        )

    def test_keyboard_interrupt(self):
        self.check_transport_exception(
            KeyboardInterrupt(),
            130,
            "OPERATOR_INTERRUPTED",
        )

    def test_keyboard_interrupt_during_configuration(self):
        with patch(
            MODULE + ".load_operator_configuration",
            side_effect=KeyboardInterrupt(),
        ):

            with patch(
                MODULE + ".execute_ssh"
            ) as transport:

                output = self.invoke(["status"])

        self.assert_local_error(
            output,
            130,
            "OPERATOR_INTERRUPTED",
            "status",
        )

        transport.assert_not_called()

    def test_unexpected_configuration_exception(self):
        with patch(
            MODULE + ".load_operator_configuration",
            side_effect=RuntimeError(
                PRIVATE_MARKER
            ),
        ):

            with patch(
                MODULE + ".execute_ssh"
            ) as transport:

                output = self.invoke(["version"])

        self.assert_local_error(
            output,
            13,
            "LOCAL_OPERATIONAL_ERROR",
            "version",
        )

        transport.assert_not_called()

    def test_protocol_exception_sanitized(self):
        with patch(
            MODULE + ".load_operator_configuration",
            return_value=self.config,
        ):

            with patch(
                MODULE + ".execute_ssh",
                return_value=self.transport_result(),
            ):

                with patch(
                    MODULE
                    + ".validate_controller_response",
                    side_effect=ControllerResponseError(
                        PRIVATE_MARKER
                    ),
                ):

                    output = self.invoke(["version"])

        self.assert_local_error(
            output,
            12,
            "CONTROLLER_PROTOCOL_ERROR",
            "version",
        )

    def check_invalid_response(self, result):
        output, _, transport = self.invoke_mocked(
            ["version"], result
        )

        self.assert_local_error(
            output,
            12,
            "CONTROLLER_PROTOCOL_ERROR",
            "version",
        )

        transport.assert_called_once()

    def test_malformed_remote_json(self):
        self.check_invalid_response(
            SSHResult(
                0,
                PRIVATE_MARKER.encode() + b"\n",
                b"",
            )
        )

    def test_empty_remote_response(self):
        self.check_invalid_response(
            SSHResult(0, b"", b"")
        )

    def test_unexpected_remote_stderr(self):
        self.check_invalid_response(
            SSHResult(
                0,
                self.encode(self.response()),
                PRIVATE_MARKER.encode(),
            )
        )

    def test_remote_command_mismatch(self):
        self.check_invalid_response(
            self.transport_result("health")
        )

    def test_remote_exit_code_mismatch(self):
        self.check_invalid_response(
            SSHResult(
                1,
                self.encode(self.response()),
                b"",
            )
        )

    def test_remote_schema_mismatch(self):
        response = self.response()

        response["schema_version"] = 2

        self.check_invalid_response(
            SSHResult(
                0, self.encode(response), b""
            )
        )

    def test_invalid_transport_result(self):
        self.check_invalid_response(None)

    def test_no_retry_on_transport_failure(self):
        self.check_transport_exception(
            SSHTransportError(PRIVATE_MARKER),
            11,
            "SSH_TRANSPORT_ERROR",
        )

    def test_no_retry_on_protocol_failure(self):
        self.check_invalid_response(
            SSHResult(0, b"invalid\n", b"")
        )


class TestOperatorArguments(OperatorTestCase):
    """Verify argument handling without SSH execution."""

    def check_invalid_arguments(self, arguments):
        with patch(
            MODULE + ".load_operator_configuration"
        ) as loader:

            with patch(
                MODULE + ".execute_ssh"
            ) as transport:

                output = self.invoke(arguments)

        self.assert_local_error(
            output,
            2,
            "INVALID_ARGUMENTS",
            None,
        )

        loader.assert_not_called()
        transport.assert_not_called()

    def test_missing_command(self):
        self.check_invalid_arguments([])

    def test_unsupported_commands(self):
        for command in (
            "reboot",
            "shutdown",
            "enter",
            "extend",
            "exit",
            "recover",
            "validate",
            "restart",
            "stop",
            "start",
            "VERSION",
        ):
            with self.subTest(command=command):
                self.check_invalid_arguments(
                    [command]
                )

    def test_command_injection_argument(self):
        self.check_invalid_arguments(
            ["version; " + PRIVATE_MARKER]
        )

    def test_multiple_commands(self):
        self.check_invalid_arguments(
            ["version", "health"]
        )

    def test_unknown_option(self):
        self.check_invalid_arguments(
            ["--unknown", "version"]
        )

    def test_option_abbreviation_rejected(self):
        self.check_invalid_arguments(
            ["--conf", "/example/config", "version"]
        )

    def test_missing_configuration_option_value(self):
        self.check_invalid_arguments(
            ["--config"]
        )

    def test_private_argument_not_disclosed(self):
        self.check_invalid_arguments(
            [PRIVATE_MARKER]
        )

    def test_help_requires_no_configuration(self):
        with patch(
            MODULE + ".load_operator_configuration"
        ) as loader:

            with patch(
                MODULE + ".execute_ssh"
            ) as transport:

                stdout = io.StringIO()
                stderr = io.StringIO()

                with redirect_stdout(stdout):
                    with redirect_stderr(stderr):

                        with self.assertRaises(
                            SystemExit
                        ) as captured:

                            main(["--help"])

        self.assertEqual(
            captured.exception.code, 0
        )

        for command in SUPPORTED_COMMANDS:
            self.assertIn(
                command, stdout.getvalue()
            )

        self.assertIn(
            "--config", stdout.getvalue()
        )

        self.assertEqual(
            stderr.getvalue(), ""
        )

        loader.assert_not_called()
        transport.assert_not_called()


class TestOperatorPrivateConfiguration(OperatorTestCase):
    """Exercise actual private configuration loading."""

    def setUp(self):
        super().setUp()

        temporary = tempfile.TemporaryDirectory()

        self.addCleanup(temporary.cleanup)

        self.directory = Path(
            temporary.name
        ).resolve()

        self.path = (
            self.directory / "operator.json"
        )

    def write_configuration(
        self,
        config=None,
        *,
        mode=0o600,
    ):
        if config is None:
            config = self.config

        self.path.write_text(
            json.dumps(config),
            encoding="utf-8",
        )

        self.path.chmod(mode)

    def invoke_actual_configuration(self):
        with patch(
            MODULE + ".execute_ssh",
            return_value=self.transport_result(),
        ) as transport:

            output = self.invoke([
                "--config",
                str(self.path),
                "version",
            ])

        return output, transport

    def check_configuration_failure(self):
        output, transport = (
            self.invoke_actual_configuration()
        )

        self.assert_local_error(
            output,
            10,
            "LOCAL_CONFIGURATION_ERROR",
            "version",
        )

        transport.assert_not_called()

        self.assertNotIn(
            str(self.path),
            output[2],
        )

    def test_actual_private_configuration(self):
        self.write_configuration()

        original = self.path.read_bytes()

        output, transport = (
            self.invoke_actual_configuration()
        )

        self.assert_remote_response(
            output, 0, self.response()
        )

        transport.assert_called_once_with(
            self.config, "version"
        )

        self.assertEqual(
            self.path.read_bytes(), original
        )

        self.assertEqual(
            self.path.stat().st_mode & 0o777,
            0o600,
        )

    def test_missing_private_configuration(self):
        self.check_configuration_failure()

    def test_insecure_configuration_permissions(self):
        for mode in (0o644, 0o640, 0o666):
            with self.subTest(mode=mode):
                self.write_configuration(mode=mode)

                self.check_configuration_failure()

    def test_malformed_configuration_json(self):
        self.path.write_text(
            PRIVATE_MARKER,
            encoding="utf-8",
        )

        self.path.chmod(0o600)

        self.check_configuration_failure()

    def test_invalid_configuration_schema(self):
        config = deepcopy(self.config)

        config["schema_version"] = 2

        self.write_configuration(config)

        self.check_configuration_failure()

    def test_invalid_ssh_destination(self):
        config = deepcopy(self.config)

        config["ssh"]["destination"] = (
            PRIVATE_MARKER
        )

        self.write_configuration(config)

        self.check_configuration_failure()

    def test_configuration_symlink_rejected(self):
        target = self.directory / "target.json"

        target.write_text(
            json.dumps(self.config),
            encoding="utf-8",
        )

        target.chmod(0o600)

        self.path.symlink_to(target)

        self.check_configuration_failure()

    def test_configuration_directory_rejected(self):
        self.path.mkdir(mode=0o700)

        self.check_configuration_failure()

    def test_duplicate_configuration_keys(self):
        self.path.write_text(
            '{"schema_version":1,'
            '"schema_version":1}',
            encoding="utf-8",
        )

        self.path.chmod(0o600)

        self.check_configuration_failure()


class TestOperatorCLI(OperatorTestCase):
    """Exercise safe local CLI subprocess entry points."""

    def execute_cli(self, arguments):
        return subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "utilities.macos.operator",
                *arguments,
            ],
            cwd=PROJECT_DIRECTORY,
            capture_output=True,
            timeout=5,
            check=False,
        )

    def test_actual_cli_help(self):
        result = self.execute_cli(["--help"])

        self.assertEqual(
            result.returncode, 0
        )

        self.assertEqual(
            result.stderr, b""
        )

        self.assertIn(
            b"version", result.stdout
        )

    def test_actual_cli_missing_command(self):
        result = self.execute_cli([])

        self.assert_local_error(
            (
                result.returncode,
                result.stdout.decode(),
                result.stderr.decode(),
            ),
            2,
            "INVALID_ARGUMENTS",
            None,
        )

    def test_actual_cli_unsupported_command(self):
        result = self.execute_cli(["reboot"])

        self.assert_local_error(
            (
                result.returncode,
                result.stdout.decode(),
                result.stderr.decode(),
            ),
            2,
            "INVALID_ARGUMENTS",
            None,
        )

    def test_actual_cli_missing_configuration(self):
        with tempfile.TemporaryDirectory() as directory:

            path = (
                Path(directory).resolve()
                / "missing.json"
            )

            result = self.execute_cli([
                "--config",
                str(path),
                "version",
            ])

        self.assert_local_error(
            (
                result.returncode,
                result.stdout.decode(),
                result.stderr.decode(),
            ),
            10,
            "LOCAL_CONFIGURATION_ERROR",
            "version",
        )


class TestOperatorOutputStreams(OperatorTestCase):
    """Verify predictable handling of unavailable output streams."""

    def invoke_failed_stdout(
        self,
        exception,
        *,
        fail_on_flush=False,
    ):
        stdout = io.StringIO()
        stderr = io.StringIO()

        method = (
            "flush" if fail_on_flush else "write"
        )

        with patch(
            MODULE + ".load_operator_configuration",
            return_value=self.config,
        ):
            with patch(
                MODULE + ".execute_ssh",
                return_value=self.transport_result(),
            ) as transport:
                with patch.object(
                    stdout,
                    method,
                    side_effect=exception,
                ):
                    with redirect_stdout(stdout):
                        with redirect_stderr(stderr):
                            returncode = main(["version"])

        transport.assert_called_once()

        self.assertEqual(returncode, 14)

        response = json.loads(stderr.getvalue())

        self.assertEqual(
            response["error"]["code"],
            "OUTPUT_STREAM_ERROR",
        )

        self.assertEqual(
            response["command"],
            "version",
        )

        self.assertNotIn(
            PRIVATE_MARKER,
            stderr.getvalue(),
        )

    def test_stdout_broken_pipe(self):
        self.invoke_failed_stdout(
            BrokenPipeError(PRIVATE_MARKER)
        )

    def test_stdout_write_failure(self):
        self.invoke_failed_stdout(
            OSError(PRIVATE_MARKER)
        )

    def test_stdout_closed_stream(self):
        self.invoke_failed_stdout(
            ValueError(PRIVATE_MARKER)
        )

    def test_stdout_flush_failure(self):
        self.invoke_failed_stdout(
            BrokenPipeError(PRIVATE_MARKER),
            fail_on_flush=True,
        )

    def test_unavailable_stderr_preserves_error(self):
        stderr = io.StringIO()

        with patch(
            MODULE + ".load_operator_configuration",
            side_effect=UtilityConfigurationError(
                PRIVATE_MARKER
            ),
        ):
            with patch(
                MODULE + ".execute_ssh"
            ) as transport:
                with patch.object(
                    stderr,
                    "write",
                    side_effect=BrokenPipeError(),
                ):
                    with redirect_stderr(stderr):
                        returncode = main(["version"])

        self.assertEqual(returncode, 10)

        transport.assert_not_called()

    def test_stderr_flush_failure_preserves_error(self):
        stderr = io.StringIO()

        with patch(
            MODULE + ".load_operator_configuration",
            side_effect=UtilityConfigurationError(
                PRIVATE_MARKER
            ),
        ):
            with patch.object(
                stderr,
                "flush",
                side_effect=OSError(),
            ):
                with redirect_stderr(stderr):
                    returncode = main(["version"])

        self.assertEqual(returncode, 10)

    def test_invalid_arguments_with_unavailable_stderr(self):
        stderr = io.StringIO()

        with patch(
            MODULE + ".execute_ssh"
        ) as transport:
            with patch.object(
                stderr,
                "write",
                side_effect=BrokenPipeError(),
            ):
                with redirect_stderr(stderr):
                    returncode = main(["reboot"])

        self.assertEqual(returncode, 2)

        transport.assert_not_called()

    def test_actual_broken_stdout_pipe(self):
        import os

        script = """
from utilities.macos import operator

operator.load_operator_configuration = (
    lambda *args, **kwargs: {}
)

from utilities.macos.ssh_transport import SSHResult

operator.execute_ssh = lambda *args: SSHResult(
    0,
    b'{"schema_version":1,"command":"version",'
    b'"success":true,'
    b'"timestamp":"2026-12-18T15:44:00Z",'
    b'"data":{},"error":null}\\n',
    b"",
)

raise SystemExit(operator.main(["version"]))
"""

        read_fd, write_fd = os.pipe()

        os.close(read_fd)

        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-c",
                    script,
                ],
                cwd=PROJECT_DIRECTORY,
                stdout=write_fd,
                stderr=subprocess.PIPE,
                timeout=5,
                check=False,
            )
        finally:
            os.close(write_fd)

        self.assertEqual(result.returncode, 14)

        response = json.loads(result.stderr)

        self.assertEqual(
            response["error"]["code"],
            "OUTPUT_STREAM_ERROR",
        )

        self.assertNotIn(
            b"Traceback", result.stderr
        )

        self.assertNotIn(
            b"Exception ignored", result.stderr
        )


class TestOperatorTransportClassification(OperatorTestCase):
    """Verify stable transport error codes and safe messages."""

    def check_classification(self, code, message):
        with patch(
            MODULE + ".load_operator_configuration",
            return_value=self.config,
        ):
            with patch(
                MODULE + ".execute_ssh",
                side_effect=SSHTransportError(
                    PRIVATE_MARKER,
                    code=code,
                ),
            ) as transport:
                output = self.invoke(["health"])

        response = self.assert_local_error(
            output,
            11,
            code,
            "health",
        )

        self.assertEqual(
            response["error"]["message"],
            message,
        )

        transport.assert_called_once()

    def test_timeout_classification(self):
        self.check_classification(
            "SSH_TIMEOUT",
            "SSH execution timed out",
        )

    def test_connection_classification(self):
        self.check_classification(
            "SSH_CONNECTION_ERROR",
            "SSH connection or session failed",
        )

    def test_stdout_limit_classification(self):
        self.check_classification(
            "SSH_STDOUT_LIMIT",
            "SSH stdout limit exceeded",
        )

    def test_stderr_limit_classification(self):
        self.check_classification(
            "SSH_STDERR_LIMIT",
            "SSH stderr limit exceeded",
        )

    def test_execution_classification(self):
        self.check_classification(
            "SSH_EXECUTION_ERROR",
            "Unable to execute SSH transport",
        )

    def test_process_termination_classification(self):
        self.check_classification(
            "SSH_PROCESS_TERMINATED",
            "SSH process terminated unexpectedly",
        )

    def test_cleanup_classification(self):
        self.check_classification(
            "SSH_CLEANUP_ERROR",
            "Unable to clean up SSH process",
        )

    def test_unsupported_command_classification(self):
        self.check_classification(
            "SSH_UNSUPPORTED_COMMAND",
            "Unsupported maintenance command",
        )

    def test_generic_transport_classification(self):
        self.check_classification(
            "SSH_TRANSPORT_ERROR",
            "SSH transport failed",
        )

    def test_unknown_transport_code_sanitized(self):
        error = SSHTransportError(
            PRIVATE_MARKER,
            code=PRIVATE_MARKER,
        )

        self.assertEqual(
            error.code,
            "SSH_TRANSPORT_ERROR",
        )

        self.assertEqual(
            error.public_message,
            "SSH transport failed",
        )

    def test_nonstring_transport_code_sanitized(self):
        for value in (None, [], {}, 123):
            with self.subTest(value=value):
                error = SSHTransportError(
                    PRIVATE_MARKER,
                    code=value,
                )

                self.assertEqual(
                    error.code,
                    "SSH_TRANSPORT_ERROR",
                )

                self.assertEqual(
                    error.public_message,
                    "SSH transport failed",
                )


if __name__ == "__main__":
    unittest.main()
