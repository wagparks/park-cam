"""Test read-only Bash operator convenience scripts.

Use isolated project directories and simulated operator
responses with the real Python standard library formatter.

No SSH connections or private configuration access occur.
"""

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from pathlib import Path


PROJECT_DIRECTORY = Path(__file__).resolve().parents[1]

WRAPPER_FILES = (
    "operator-common.sh",
    "park-version.sh",
    "park-health.sh",
    "park-status.sh",
)


class TestOperatorWrappers(unittest.TestCase):
    """Verify wrapper behavior in an isolated project."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name).resolve()

        self.project = self.root / "project with spaces"

        self.wrappers = (
            self.project / "utilities" / "macos"
        )

        self.wrappers.mkdir(parents=True)

        self.bin = self.root / "bin"
        self.bin.mkdir()

        self.python = (
            self.project / ".venv" / "bin" / "python"
        )

        self.python.parent.mkdir(parents=True)

        for filename in WRAPPER_FILES:
            shutil.copy2(
                PROJECT_DIRECTORY
                / "utilities"
                / "macos"
                / filename,
                self.wrappers / filename,
            )

        self.log = self.root / "operator-invocation.json"

        self.formatter_log = (
            self.root / "formatter-invocation.json"
        )

        self.environment = os.environ.copy()

        for name in (
            "BASH_ENV",
            "ENV",
            "CDPATH",
            "SHELLOPTS",
            "BASHOPTS",
            "PYTHONPATH",
            "PYTHONHOME",
        ):
            self.environment.pop(name, None)

        self.environment.update({
            "PATH": str(self.bin),
            "REAL_PYTHON": sys.executable,
            "FAKE_OPERATOR_LOG": str(self.log),
            "FAKE_FORMATTER_LOG": str(self.formatter_log),
            "FAKE_OPERATOR_EXIT": "0",
            "FAKE_FORMATTER_EXIT": "0",
            "FAKE_OUTPUT_MODE": "normal",
        })

        dirname = shutil.which(
            "dirname",
            path="/usr/bin:/bin",
        )

        self.assertIsNotNone(dirname)

        (self.bin / "dirname").symlink_to(dirname)

        self.create_fake_python()

    def create_fake_python(self):
        """Intercept operator calls and delegate formatting."""

        source = '''#!/bin/bash

exec "$REAL_PYTHON" -B -c '
import json
import os
import sys

arguments = sys.argv[1:]

if arguments == ["-B", "-m", "json.tool"]:
    with open(
        os.environ["FAKE_FORMATTER_LOG"],
        "w",
        encoding="utf-8",
    ) as stream:
        json.dump(arguments, stream)

    formatter_exit = int(
        os.environ["FAKE_FORMATTER_EXIT"]
    )

    if formatter_exit:
        print(
            "private formatter diagnostic",
            file=sys.stderr,
        )

        raise SystemExit(formatter_exit)

    python = os.environ["REAL_PYTHON"]

    os.execv(
        python,
        [python, "-B", "-m", "json.tool"],
    )

assert arguments[:3] == [
    "-B",
    "-m",
    "utilities.macos.operator",
]

with open(
    os.environ["FAKE_OPERATOR_LOG"],
    "w",
    encoding="utf-8",
) as stream:
    json.dump({
        "arguments": arguments,
        "cwd": os.getcwd(),
    }, stream)

returncode = int(
    os.environ["FAKE_OPERATOR_EXIT"]
)

mode = os.environ["FAKE_OUTPUT_MODE"]

if mode == "local_error":
    print(
        json.dumps({
            "success": False,
            "error": {"code": "SSH_TIMEOUT"},
        }, separators=(",", ":")),
        file=sys.stderr,
    )

elif mode == "empty":
    pass

elif mode == "malformed":
    print("private malformed diagnostic")

elif mode == "normal":
    print(json.dumps({
        "command": arguments[3],
        "success": returncode == 0,
        "data": {
            "example": 123,
            "nested": {
                "available": True,
                "description": "Dog Park",
            },
        },
    }, separators=(",", ":")))

else:
    raise AssertionError("Unexpected test mode")

raise SystemExit(returncode)
' "$@"
'''

        self.python.write_text(
            source,
            encoding="utf-8",
        )

        self.python.chmod(0o755)

    def invoke(
        self,
        command="health",
        arguments=(),
    ):
        return subprocess.run(
            [
                "/bin/bash",
                str(
                    self.wrappers
                    / f"park-{command}.sh"
                ),
                *arguments,
            ],
            cwd=self.root,
            env=self.environment,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def invocation(self):
        return json.loads(
            self.log.read_text(encoding="utf-8")
        )

    def assert_success(self, result, command):
        self.assertEqual(
            result.returncode,
            0,
            result.stderr,
        )

        self.assertEqual(result.stderr, "")

        response = json.loads(result.stdout)

        self.assertEqual(
            response["command"],
            command,
        )

        self.assertIs(
            response["success"],
            True,
        )

        self.assertEqual(
            response["data"]["example"],
            123,
        )

        self.assertIs(
            response["data"]["nested"]["available"],
            True,
        )

        return response

    def assert_wrapper_error(
        self,
        result,
        returncode,
        code,
    ):
        self.assertEqual(
            result.returncode,
            returncode,
        )

        self.assertEqual(result.stdout, "")

        response = json.loads(result.stderr)

        self.assertEqual(
            response["source"],
            "macos_wrapper",
        )

        self.assertIs(
            response["success"],
            False,
        )

        self.assertEqual(
            response["error"]["code"],
            code,
        )

        return response

    def test_version_wrapper(self):
        self.assert_success(
            self.invoke("version"),
            "version",
        )

    def test_health_wrapper(self):
        self.assert_success(
            self.invoke("health"),
            "health",
        )

    def test_status_wrapper(self):
        self.assert_success(
            self.invoke("status"),
            "status",
        )

    def test_formatted_json_default(self):
        result = self.invoke()

        self.assert_success(result, "health")

        self.assertGreater(
            result.stdout.count("\n"),
            1,
        )

        self.assertIn(
            '    "command": "health"',
            result.stdout,
        )

        self.assertTrue(
            self.formatter_log.exists()
        )

    def test_real_standard_library_formatter(self):
        result = self.invoke()

        response = self.assert_success(
            result,
            "health",
        )

        self.assertEqual(
            result.stdout,
            json.dumps(response, indent=4) + "\n",
        )

        self.assertEqual(
            json.loads(
                self.formatter_log.read_text(
                    encoding="utf-8"
                )
            ),
            ["-B", "-m", "json.tool"],
        )

    def test_raw_json_option(self):
        result = self.invoke(
            arguments=("--raw",)
        )

        self.assert_success(result, "health")

        self.assertEqual(
            result.stdout.count("\n"),
            1,
        )

        self.assertFalse(
            self.formatter_log.exists()
        )

    def test_formatted_and_raw_json_equivalent(self):
        formatted = self.invoke()

        raw = self.invoke(
            arguments=("--raw",)
        )

        self.assertEqual(
            json.loads(formatted.stdout),
            json.loads(raw.stdout),
        )

    def test_no_jq_dependency(self):
        self.assertIsNone(
            shutil.which(
                "jq",
                path=str(self.bin),
            )
        )

        self.assert_success(
            self.invoke(),
            "health",
        )

    def test_raw_bypasses_failing_formatter(self):
        self.environment[
            "FAKE_FORMATTER_EXIT"
        ] = "1"

        result = self.invoke(
            arguments=("--raw",)
        )

        self.assert_success(result, "health")

        self.assertFalse(
            self.formatter_log.exists()
        )

    def test_working_directory_independent(self):
        self.assert_success(
            self.invoke(),
            "health",
        )

        self.assertEqual(
            self.invocation()["cwd"],
            str(self.project),
        )

    def test_project_path_with_spaces(self):
        self.assertIn(" ", str(self.project))

        self.assert_success(
            self.invoke(),
            "health",
        )

    def test_python_module_arguments(self):
        self.assert_success(
            self.invoke(),
            "health",
        )

        self.assertEqual(
            self.invocation()["arguments"],
            [
                "-B",
                "-m",
                "utilities.macos.operator",
                "health",
            ],
        )

    def test_alternate_configuration(self):
        path = "/example/private config.json"

        result = self.invoke(
            arguments=("--config", path)
        )

        self.assert_success(result, "health")

        self.assertEqual(
            self.invocation()["arguments"][-2:],
            ["--config", path],
        )

    def test_configuration_equals_syntax(self):
        option = "--config=/example/private.json"

        result = self.invoke(
            arguments=(option,)
        )

        self.assert_success(result, "health")

        self.assertEqual(
            self.invocation()["arguments"][-1],
            option,
        )

    def test_raw_with_alternate_configuration(self):
        path = "/example/private.json"

        result = self.invoke(
            arguments=("--raw", "--config", path)
        )

        self.assert_success(result, "health")

        self.assertEqual(
            result.stdout.count("\n"),
            1,
        )

        self.assertEqual(
            self.invocation()["arguments"][-2:],
            ["--config", path],
        )

    def test_remote_failure_exit_preserved(self):
        for code in (1, 2, 3, 4, 5):
            with self.subTest(code=code):
                self.environment[
                    "FAKE_OPERATOR_EXIT"
                ] = str(code)

                result = self.invoke()

                self.assertEqual(
                    result.returncode,
                    code,
                )

                self.assertIs(
                    json.loads(
                        result.stdout
                    )["success"],
                    False,
                )

                self.assertEqual(
                    result.stderr,
                    "",
                )

    def test_local_failure_exit_preserved(self):
        for code in (2, 10, 11, 12, 13, 14, 130):
            with self.subTest(code=code):
                self.environment[
                    "FAKE_OPERATOR_EXIT"
                ] = str(code)

                self.environment[
                    "FAKE_OUTPUT_MODE"
                ] = "local_error"

                result = self.invoke()

                self.assertEqual(
                    result.returncode,
                    code,
                )

                self.assertEqual(
                    result.stdout,
                    "",
                )

                self.assertEqual(
                    result.stderr.count("\n"),
                    1,
                )

                self.assertEqual(
                    json.loads(
                        result.stderr
                    )["error"]["code"],
                    "SSH_TIMEOUT",
                )

                self.assertFalse(
                    self.formatter_log.exists()
                )

    def test_raw_local_failure_preserved(self):
        self.environment[
            "FAKE_OPERATOR_EXIT"
        ] = "11"

        self.environment[
            "FAKE_OUTPUT_MODE"
        ] = "local_error"

        result = self.invoke(
            arguments=("--raw",)
        )

        self.assertEqual(result.returncode, 11)
        self.assertEqual(result.stdout, "")

        self.assertEqual(
            json.loads(
                result.stderr
            )["error"]["code"],
            "SSH_TIMEOUT",
        )

        self.assertFalse(
            self.formatter_log.exists()
        )

    def test_raw_remote_failure_preserved(self):
        self.environment[
            "FAKE_OPERATOR_EXIT"
        ] = "3"

        result = self.invoke(
            arguments=("--raw",)
        )

        self.assertEqual(result.returncode, 3)

        self.assertIs(
            json.loads(result.stdout)["success"],
            False,
        )

    def test_formatter_failure(self):
        self.environment[
            "FAKE_FORMATTER_EXIT"
        ] = "1"

        result = self.invoke()

        self.assert_wrapper_error(
            result,
            14,
            "JSON_FORMAT_ERROR",
        )

        self.assertNotIn(
            "private formatter diagnostic",
            result.stderr,
        )

    def test_malformed_json_rejected(self):
        self.environment[
            "FAKE_OUTPUT_MODE"
        ] = "malformed"

        result = self.invoke()

        self.assert_wrapper_error(
            result,
            14,
            "JSON_FORMAT_ERROR",
        )

        self.assertNotIn(
            "private malformed diagnostic",
            result.stderr,
        )

    def test_operator_failure_takes_precedence(self):
        self.environment[
            "FAKE_OPERATOR_EXIT"
        ] = "3"

        self.environment[
            "FAKE_FORMATTER_EXIT"
        ] = "1"

        result = self.invoke()

        self.assertEqual(result.returncode, 3)
        self.assertEqual(result.stdout, "")

    def test_empty_successful_response_rejected(self):
        self.environment[
            "FAKE_OUTPUT_MODE"
        ] = "empty"

        result = self.invoke()

        self.assert_wrapper_error(
            result,
            14,
            "JSON_FORMAT_ERROR",
        )

        self.assertFalse(
            self.formatter_log.exists()
        )

    def test_empty_failed_response_preserves_exit(self):
        self.environment[
            "FAKE_OUTPUT_MODE"
        ] = "empty"

        self.environment[
            "FAKE_OPERATOR_EXIT"
        ] = "11"

        result = self.invoke()

        self.assertEqual(result.returncode, 11)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "")

        self.assertFalse(
            self.formatter_log.exists()
        )

    def test_missing_python_environment(self):
        self.python.unlink()

        result = self.invoke()

        self.assert_wrapper_error(
            result,
            13,
            "PYTHON_ENVIRONMENT_ERROR",
        )

    def test_nonexecutable_python_environment(self):
        self.python.chmod(0o644)

        result = self.invoke()

        self.assert_wrapper_error(
            result,
            13,
            "PYTHON_ENVIRONMENT_ERROR",
        )

        self.assertFalse(self.log.exists())

    def test_help_requires_no_python(self):
        self.python.unlink()

        result = self.invoke(
            arguments=("--help",)
        )

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")

        self.assertIn("--raw", result.stdout)
        self.assertIn("--config", result.stdout)

        self.assertFalse(self.log.exists())

    def test_short_help_option(self):
        result = self.invoke(
            arguments=("-h",)
        )

        self.assertEqual(result.returncode, 0)

        self.assertIn(
            "Usage:",
            result.stdout,
        )

        self.assertFalse(self.log.exists())

    def test_invalid_argument_rejected(self):
        result = self.invoke(
            arguments=("reboot",)
        )

        self.assert_wrapper_error(
            result,
            2,
            "INVALID_ARGUMENTS",
        )

        self.assertFalse(self.log.exists())

    def test_missing_configuration_value(self):
        result = self.invoke(
            arguments=("--config",)
        )

        self.assert_wrapper_error(
            result,
            2,
            "INVALID_ARGUMENTS",
        )

        self.assertFalse(self.log.exists())

    def test_invalid_configuration_option_value(self):
        result = self.invoke(
            arguments=("--config", "--raw")
        )

        self.assert_wrapper_error(
            result,
            2,
            "INVALID_ARGUMENTS",
        )

        self.assertFalse(self.log.exists())

    def test_invalid_argument_sanitized(self):
        marker = "private diagnostic marker"

        result = self.invoke(
            arguments=(marker,)
        )

        self.assert_wrapper_error(
            result,
            2,
            "INVALID_ARGUMENTS",
        )

        self.assertNotIn(
            marker,
            result.stderr,
        )

        self.assertFalse(self.log.exists())

    def test_shell_metacharacters_not_executed(self):
        target = self.root / "unexpected-file"

        argument = (
            f"/example/$(touch '{target}')"
        )

        result = self.invoke(
            arguments=("--config", argument)
        )

        self.assert_success(result, "health")

        self.assertFalse(target.exists())

        self.assertEqual(
            self.invocation()["arguments"][-1],
            argument,
        )

    def test_wrapper_executable_permissions(self):
        for command in (
            "version",
            "health",
            "status",
        ):
            with self.subTest(command=command):
                path = (
                    PROJECT_DIRECTORY
                    / "utilities"
                    / "macos"
                    / f"park-{command}.sh"
                )

                self.assertTrue(
                    os.access(path, os.X_OK)
                )


if __name__ == "__main__":
    unittest.main()
