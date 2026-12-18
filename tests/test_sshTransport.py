"""Test secure command construction and bounded SSH execution.

All process execution tests use local Python subprocesses.
Actual SSH execution is mocked. No network access is required.
"""

import json
import os
import signal
import subprocess
import sys
import time
import unittest

from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from utilities.configuration import UtilityConfigurationError

from utilities.macos.ssh_transport import (
    COMMAND_TIMEOUT_SECONDS,
    MAX_STDOUT_BYTES,
    MAX_STDERR_BYTES,
    SSH_EXECUTABLE,
    SUPPORTED_COMMANDS,
    SSHResult,
    SSHTransportError,
    _run_bounded_process,
    _terminate_process,
    build_remote_command,
    build_ssh_arguments,
    execute_ssh,
)


MODULE = "utilities.macos.ssh_transport"

PROJECT_DIRECTORY = Path(__file__).resolve().parents[1]

EXAMPLE_CONFIGURATION = (
    PROJECT_DIRECTORY
    / "utilities"
    / "macos"
    / "config"
    / "config.example.json"
)


class TestSSHCommandConstruction(unittest.TestCase):
    """Validate the SSH command authorization boundary."""

    def setUp(self):
        self.config = json.loads(
            EXAMPLE_CONFIGURATION.read_text(
                encoding="utf-8"
            )
        )

    def test_supported_commands(self):
        self.assertEqual(
            SUPPORTED_COMMANDS,
            ("version", "health", "status"),
        )

    def test_version_command(self):
        self.assertEqual(
            build_remote_command(
                self.config, "version"
            ),
            'cd "${HOME}"/park-cam-dev && '
            'exec .venv/bin/python -B -m '
            'utilities.raspberrypi.maintenance version',
        )

    def test_health_command(self):
        self.assertTrue(
            build_remote_command(
                self.config, "health"
            ).endswith(" health")
        )

    def test_status_command(self):
        self.assertTrue(
            build_remote_command(
                self.config, "status"
            ).endswith(" status")
        )

    def test_unsupported_commands(self):
        for command in (
            "enter",
            "extend",
            "exit",
            "recover",
            "validate",
            "reboot",
            "shutdown",
            "help",
            "--help",
            "VERSION",
        ):
            with self.subTest(command=command):
                with self.assertRaises(
                    SSHTransportError
                ):
                    build_remote_command(
                        self.config, command
                    )

    def test_invalid_command_types(self):
        for command in (
            None, True, False, 1, [], {}, b"version"
        ):
            with self.subTest(command=command):
                with self.assertRaises(
                    SSHTransportError
                ):
                    build_ssh_arguments(
                        self.config, command
                    )

    def test_command_injection_rejected(self):
        for command in (
            "version; reboot",
            "version && shutdown",
            "version | command",
            "version\ncommand",
            "version$(command)",
            "version`command`",
            "version ",
            " version",
            "",
        ):
            with self.subTest(command=command):
                with self.assertRaises(
                    SSHTransportError
                ):
                    build_ssh_arguments(
                        self.config, command
                    )

    def test_absolute_remote_directory(self):
        self.config["remote"][
            "application_directory"
        ] = "/srv/park-cam-dev"

        self.assertTrue(
            build_remote_command(
                self.config, "version"
            ).startswith(
                "cd /srv/park-cam-dev && "
            )
        )

    def test_absolute_python_path(self):
        self.config["remote"][
            "python"
        ] = "/usr/bin/python3"

        self.assertIn(
            "exec /usr/bin/python3 -B",
            build_remote_command(
                self.config, "version"
            ),
        )

    def test_home_relative_python_path(self):
        self.config["remote"][
            "python"
        ] = "~/venv/bin/python"

        self.assertIn(
            'exec "${HOME}"/venv/bin/python -B',
            build_remote_command(
                self.config, "version"
            ),
        )

    def test_bare_python_executable(self):
        self.config["remote"][
            "python"
        ] = "python3"

        self.assertIn(
            "exec python3 -B",
            build_remote_command(
                self.config, "version"
            ),
        )

    def test_local_home_not_expanded(self):
        with patch.dict(
            os.environ,
            {"HOME": "/local/test/developer"},
        ):
            command = build_remote_command(
                self.config, "version"
            )

        self.assertIn(
            '"${HOME}"/park-cam-dev',
            command,
        )

        self.assertNotIn(
            "/local/test/developer",
            command,
        )

    def test_configuration_not_modified(self):
        original = deepcopy(self.config)

        for command in SUPPORTED_COMMANDS:
            build_ssh_arguments(
                self.config, command
            )

        self.assertEqual(
            self.config, original
        )

    def test_invalid_destination_rejected(self):
        self.config["ssh"][
            "destination"
        ] = "-oProxyCommand=command"

        with self.assertRaises(
            UtilityConfigurationError
        ):
            build_ssh_arguments(
                self.config, "version"
            )

    def test_invalid_remote_path_rejected(self):
        self.config["remote"][
            "application_directory"
        ] = "~/park-cam-dev; command"

        with self.assertRaises(
            UtilityConfigurationError
        ):
            build_remote_command(
                self.config, "version"
            )

    def test_invalid_controller_module_rejected(self):
        self.config["remote"][
            "controller_module"
        ] = "os"

        with self.assertRaises(
            UtilityConfigurationError
        ):
            build_ssh_arguments(
                self.config, "version"
            )

    def test_native_ssh_executable(self):
        arguments = build_ssh_arguments(
            self.config, "version"
        )

        self.assertEqual(
            SSH_EXECUTABLE, "/usr/bin/ssh"
        )

        self.assertEqual(
            arguments[0], SSH_EXECUTABLE
        )

    def test_destination_argument_boundary(self):
        arguments = build_ssh_arguments(
            self.config, "version"
        )

        self.assertEqual(
            arguments[-3:], [
                "--",
                "wagpark",
                build_remote_command(
                    self.config, "version"
                ),
            ]
        )

    def test_alternate_ssh_destination(self):
        self.config["ssh"][
            "destination"
        ] = "operator@park-server"

        arguments = build_ssh_arguments(
            self.config, "version"
        )

        self.assertEqual(
            arguments[-2],
            "operator@park-server",
        )

    def test_required_security_options(self):
        arguments = build_ssh_arguments(
            self.config, "version"
        )

        self.assertIn("-T", arguments)

        for option in (
            "BatchMode=yes",
            "StrictHostKeyChecking=yes",
            "ConnectionAttempts=1",
            "ForwardAgent=no",
            "ForwardX11=no",
            "ClearAllForwardings=yes",
            "ControlMaster=no",
            "ControlPath=none",
            "PermitLocalCommand=no",
            "RemoteCommand=none",
            "RequestTTY=no",
            "UpdateHostKeys=no",
        ):
            with self.subTest(option=option):
                index = arguments.index(option)

                self.assertEqual(
                    arguments[index - 1], "-o"
                )

    def test_configured_ssh_timeouts(self):
        self.config["ssh"].update({
            "connect_timeout_seconds": 15,
            "server_alive_interval_seconds": 20,
            "server_alive_count_max": 2,
        })

        arguments = build_ssh_arguments(
            self.config, "status"
        )

        self.assertIn(
            "ConnectTimeout=15", arguments
        )

        self.assertIn(
            "ServerAliveInterval=20", arguments
        )

        self.assertIn(
            "ServerAliveCountMax=2", arguments
        )


class TestBoundedProcessExecution(unittest.TestCase):
    """Exercise transport using local subprocesses only."""

    def run_process(
        self,
        source,
        *,
        timeout=5,
        stdout_limit=4096,
        stderr_limit=4096,
    ):
        return _run_bounded_process(
            [
                sys.executable,
                "-B",
                "-c",
                source,
            ],
            timeout_seconds=timeout,
            max_stdout_bytes=stdout_limit,
            max_stderr_bytes=stderr_limit,
        )

    def test_successful_execution(self):
        result = self.run_process(
            "print('success')"
        )

        self.assertEqual(
            result,
            SSHResult(0, b"success\n", b""),
        )

    def test_separate_output_streams(self):
        result = self.run_process(
            "import sys; "
            "sys.stdout.write('output'); "
            "sys.stderr.write('diagnostic')"
        )

        self.assertEqual(
            result,
            SSHResult(
                0, b"output", b"diagnostic"
            ),
        )

    def test_nonzero_exit_code_preserved(self):
        result = self.run_process(
            "import sys; sys.exit(3)"
        )

        self.assertEqual(
            result.returncode, 3
        )

    def test_empty_output(self):
        self.assertEqual(
            self.run_process("pass"),
            SSHResult(0, b"", b""),
        )

    def test_binary_output_preserved(self):
        result = self.run_process(
            "import sys; "
            "sys.stdout.buffer.write(b'\\xff\\x00')"
        )

        self.assertEqual(
            result.stdout, b"\xff\x00"
        )

    def test_stdin_is_closed(self):
        result = self.run_process(
            "import sys; "
            "print(len(sys.stdin.read()))"
        )

        self.assertEqual(
            result.stdout, b"0\n"
        )

    def test_exact_stdout_limit(self):
        result = self.run_process(
            "import os; "
            "os.write(1, b'x' * 4096)"
        )

        self.assertEqual(
            len(result.stdout), 4096
        )

    def test_exact_stderr_limit(self):
        result = self.run_process(
            "import os; "
            "os.write(2, b'x' * 4096)"
        )

        self.assertEqual(
            len(result.stderr), 4096
        )

    def test_stdout_overflow(self):
        with self.assertRaisesRegex(
            SSHTransportError,
            "^SSH stdout limit exceeded$",
        ):
            self.run_process(
                "import os; "
                "os.write(1, b'x' * 4097)"
            )

    def test_stderr_overflow(self):
        with self.assertRaisesRegex(
            SSHTransportError,
            "^SSH stderr limit exceeded$",
        ):
            self.run_process(
                "import os; "
                "os.write(2, b'x' * 4097)"
            )

    def test_concurrent_output_streams(self):
        result = self.run_process(
            "import os; "
            "[(os.write(1, b'x' * 4096), "
            "os.write(2, b'y' * 4096)) "
            "for _ in range(64)]",
            stdout_limit=262144,
            stderr_limit=262144,
        )

        self.assertEqual(
            result.stdout, b"x" * 262144
        )

        self.assertEqual(
            result.stderr, b"y" * 262144
        )

    def test_execution_timeout(self):
        started = time.monotonic()

        with self.assertRaisesRegex(
            SSHTransportError,
            "^SSH execution timed out$",
        ):
            self.run_process(
                "import time; time.sleep(30)",
                timeout=0.3,
            )

        self.assertLess(
            time.monotonic() - started, 5
        )

    def test_timeout_after_streams_close(self):
        with self.assertRaisesRegex(
            SSHTransportError,
            "^SSH execution timed out$",
        ):
            self.run_process(
                "import os, time; "
                "os.close(1); os.close(2); "
                "time.sleep(30)",
                timeout=0.3,
            )

    def test_continuous_excessive_output(self):
        with self.assertRaisesRegex(
            SSHTransportError,
            "^SSH stdout limit exceeded$",
        ):
            self.run_process(
                "import os; "
                "exec('while True:\\n"
                " os.write(1, b\"x\" * 4096)')",
                stdout_limit=8192,
            )

    def test_missing_executable(self):
        with self.assertRaisesRegex(
            SSHTransportError,
            "^Unable to execute SSH transport$",
        ):
            _run_bounded_process(
                ["/nonexistent/wag-test-executable"],
                timeout_seconds=1,
                max_stdout_bytes=4096,
                max_stderr_bytes=4096,
            )

    def test_timeout_reaps_child_process(self):
        real_popen = subprocess.Popen

        children = []

        def capture_process(*args, **kwargs):
            process = real_popen(
                *args, **kwargs
            )

            children.append(process)

            return process

        with patch(
            MODULE + ".subprocess.Popen",
            side_effect=capture_process,
        ):
            with self.assertRaises(
                SSHTransportError
            ):
                self.run_process(
                    "import time; time.sleep(30)",
                    timeout=0.3,
                )

        self.assertEqual(len(children), 1)

        process = children[0]

        self.assertEqual(
            process.returncode, -signal.SIGKILL
        )

        self.assertTrue(process.stdout.closed)
        self.assertTrue(process.stderr.closed)

    def test_overflow_reaps_child_process(self):
        real_popen = subprocess.Popen

        children = []

        def capture_process(*args, **kwargs):
            process = real_popen(
                *args, **kwargs
            )

            children.append(process)

            return process

        with patch(
            MODULE + ".subprocess.Popen",
            side_effect=capture_process,
        ):
            with self.assertRaises(
                SSHTransportError
            ):
                self.run_process(
                    "import os, time; "
                    "os.write(1, b'x' * 4097); "
                    "time.sleep(30)"
                )

        self.assertEqual(len(children), 1)

        process = children[0]

        self.assertEqual(
            process.returncode, -signal.SIGKILL
        )

        self.assertTrue(process.stdout.closed)
        self.assertTrue(process.stderr.closed)

    def test_keyboard_interrupt_cleanup(self):
        real_popen = subprocess.Popen

        children = []

        def capture_process(*args, **kwargs):
            process = real_popen(
                *args, **kwargs
            )

            children.append(process)

            return process

        with patch(
            MODULE + ".subprocess.Popen",
            side_effect=capture_process,
        ):
            with patch(
                MODULE + ".selectors.DefaultSelector",
                side_effect=KeyboardInterrupt,
            ):
                with self.assertRaises(
                    KeyboardInterrupt
                ):
                    self.run_process(
                        "import time; time.sleep(30)"
                    )

        self.assertEqual(len(children), 1)

        process = children[0]

        self.assertEqual(
            process.returncode, -signal.SIGKILL
        )

        self.assertTrue(process.stdout.closed)
        self.assertTrue(process.stderr.closed)

    def test_successful_execution_closes_pipes(self):
        real_popen = subprocess.Popen

        children = []

        def capture_process(*args, **kwargs):
            process = real_popen(
                *args, **kwargs
            )

            children.append(process)

            return process

        with patch(
            MODULE + ".subprocess.Popen",
            side_effect=capture_process,
        ):
            result = self.run_process(
                "print('success')"
            )

        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(children), 1)

        process = children[0]

        self.assertEqual(process.returncode, 0)
        self.assertTrue(process.stdout.closed)
        self.assertTrue(process.stderr.closed)


class TestSSHExecutionInterface(unittest.TestCase):
    """Test the public SSH interface without network access."""

    def setUp(self):
        self.config = json.loads(
            EXAMPLE_CONFIGURATION.read_text(
                encoding="utf-8"
            )
        )

    def test_successful_execution(self):
        expected = SSHResult(
            0, b'{"success": true}\n', b""
        )

        with patch(
            MODULE + "._run_bounded_process",
            return_value=expected,
        ) as mocked:
            result = execute_ssh(
                self.config, "version"
            )

        self.assertEqual(result, expected)
        mocked.assert_called_once()

    def test_execution_resource_limits(self):
        with patch(
            MODULE + "._run_bounded_process",
            return_value=SSHResult(0, b"", b""),
        ) as mocked:
            execute_ssh(
                self.config, "health"
            )

        self.assertEqual(
            mocked.call_args.kwargs,
            {
                "timeout_seconds":
                    COMMAND_TIMEOUT_SECONDS,
                "max_stdout_bytes":
                    MAX_STDOUT_BYTES,
                "max_stderr_bytes":
                    MAX_STDERR_BYTES,
            },
        )

        self.assertEqual(
            COMMAND_TIMEOUT_SECONDS, 60
        )

        self.assertEqual(
            MAX_STDOUT_BYTES, 1048576
        )

        self.assertEqual(
            MAX_STDERR_BYTES, 65536
        )

    def test_controller_error_codes_preserved(self):
        for code in (1, 2, 3, 4, 5):
            with self.subTest(code=code):
                expected = SSHResult(
                    code, b"error", b""
                )

                with patch(
                    MODULE + "._run_bounded_process",
                    return_value=expected,
                ):
                    self.assertEqual(
                        execute_ssh(
                            self.config, "status"
                        ),
                        expected,
                    )

    def test_ssh_failure_classification(self):
        with patch(
            MODULE + "._run_bounded_process",
            return_value=SSHResult(
                255, b"", b"private diagnostic"
            ),
        ):
            with self.assertRaisesRegex(
                SSHTransportError,
                "^SSH connection or session failed$",
            ):
                execute_ssh(
                    self.config, "version"
                )

    def test_negative_exit_code_classification(self):
        with patch(
            MODULE + "._run_bounded_process",
            return_value=SSHResult(
                -9, b"", b"private diagnostic"
            ),
        ):
            with self.assertRaisesRegex(
                SSHTransportError,
                "^SSH process terminated unexpectedly$",
            ):
                execute_ssh(
                    self.config, "version"
                )

    def test_no_retry_on_transport_failure(self):
        with patch(
            MODULE + "._run_bounded_process",
            side_effect=SSHTransportError(
                "SSH execution timed out"
            ),
        ) as mocked:
            with self.assertRaises(
                SSHTransportError
            ):
                execute_ssh(
                    self.config, "health"
                )

        mocked.assert_called_once()

    def test_no_retry_on_ssh_failure(self):
        with patch(
            MODULE + "._run_bounded_process",
            return_value=SSHResult(
                255, b"", b""
            ),
        ) as mocked:
            with self.assertRaises(
                SSHTransportError
            ):
                execute_ssh(
                    self.config, "health"
                )

        mocked.assert_called_once()

    def test_unsupported_command_never_executes(self):
        with patch(
            MODULE + "._run_bounded_process"
        ) as mocked:
            with self.assertRaises(
                SSHTransportError
            ):
                execute_ssh(
                    self.config, "reboot"
                )

        mocked.assert_not_called()

    def test_invalid_configuration_never_executes(self):
        self.config["ssh"][
            "destination"
        ] = "-invalid"

        with patch(
            MODULE + "._run_bounded_process"
        ) as mocked:
            with self.assertRaises(
                UtilityConfigurationError
            ):
                execute_ssh(
                    self.config, "version"
                )

        mocked.assert_not_called()

    def test_raw_diagnostics_not_exposed(self):
        sensitive = b"private diagnostic marker"

        with patch(
            MODULE + "._run_bounded_process",
            return_value=SSHResult(
                255, sensitive, sensitive
            ),
        ):
            with self.assertRaises(
                SSHTransportError
            ) as captured:
                execute_ssh(
                    self.config, "version"
                )

        self.assertNotIn(
            sensitive.decode(),
            str(captured.exception),
        )


class TestSSHErrorClassification(unittest.TestCase):
    """Verify classification at actual transport failure sites."""

    def setUp(self):
        from utilities.macos import ssh_transport

        self.transport = ssh_transport

        path = (
            Path(__file__).resolve().parents[1]
            / "utilities"
            / "macos"
            / "config"
            / "config.example.json"
        )

        self.config = json.loads(
            path.read_text(encoding="utf-8")
        )

    def check_process_failure(
        self,
        script,
        expected_code,
        *,
        timeout=5,
        stdout_limit=1024,
        stderr_limit=1024,
    ):
        with self.assertRaises(
            self.transport.SSHTransportError
        ) as captured:
            self.transport._run_bounded_process(
                [sys.executable, "-B", "-c", script],
                timeout_seconds=timeout,
                max_stdout_bytes=stdout_limit,
                max_stderr_bytes=stderr_limit,
            )

        self.assertEqual(
            captured.exception.code,
            expected_code,
        )

    def test_actual_timeout_code(self):
        self.check_process_failure(
            "import time; time.sleep(10)",
            "SSH_TIMEOUT",
            timeout=0.2,
        )

    def test_actual_stdout_limit_code(self):
        self.check_process_failure(
            "import os; os.write(1, b'x' * 4096)",
            "SSH_STDOUT_LIMIT",
        )

    def test_actual_stderr_limit_code(self):
        self.check_process_failure(
            "import os; os.write(2, b'x' * 4096)",
            "SSH_STDERR_LIMIT",
        )

    def test_actual_execution_failure_code(self):
        from unittest.mock import patch

        with patch.object(
            self.transport.subprocess,
            "Popen",
            side_effect=FileNotFoundError(),
        ):
            with self.assertRaises(
                self.transport.SSHTransportError
            ) as captured:
                self.transport._run_bounded_process(
                    ["/example/missing/executable"],
                    timeout_seconds=5,
                    max_stdout_bytes=1024,
                    max_stderr_bytes=1024,
                )

        self.assertEqual(
            captured.exception.code,
            "SSH_EXECUTION_ERROR",
        )

    def test_unsupported_command_code(self):
        with self.assertRaises(
            self.transport.SSHTransportError
        ) as captured:
            self.transport.build_ssh_arguments(
                self.config,
                "reboot",
            )

        self.assertEqual(
            captured.exception.code,
            "SSH_UNSUPPORTED_COMMAND",
        )

    def check_ssh_exit_code(
        self, returncode, expected_code
    ):
        from unittest.mock import patch

        with patch.object(
            self.transport,
            "_run_bounded_process",
            return_value=self.transport.SSHResult(
                returncode,
                b"",
                b"private diagnostic",
            ),
        ):
            with self.assertRaises(
                self.transport.SSHTransportError
            ) as captured:
                self.transport.execute_ssh(
                    self.config,
                    "version",
                )

        self.assertEqual(
            captured.exception.code,
            expected_code,
        )

        self.assertNotIn(
            "private diagnostic",
            captured.exception.public_message,
        )

    def test_ssh_connection_failure_code(self):
        self.check_ssh_exit_code(
            255,
            "SSH_CONNECTION_ERROR",
        )

    def test_ssh_process_termination_code(self):
        self.check_ssh_exit_code(
            -9,
            "SSH_PROCESS_TERMINATED",
        )

    def test_process_cleanup_failure_code(self):
        from unittest.mock import Mock, patch

        process = Mock()
        process.pid = 12345

        process.wait.side_effect = (
            subprocess.TimeoutExpired(
                "example",
                2,
            )
        )

        with patch.object(
            self.transport.os,
            "killpg",
        ):
            with self.assertRaises(
                self.transport.SSHTransportError
            ) as captured:
                self.transport._terminate_process(
                    process
                )

        self.assertEqual(
            captured.exception.code,
            "SSH_CLEANUP_ERROR",
        )


if __name__ == "__main__":
    unittest.main()
