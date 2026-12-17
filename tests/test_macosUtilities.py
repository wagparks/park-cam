"""Regression tests for macOS development utilities."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(
    sys.platform == "darwin",
    "macOS utility tests require macOS",
)
class TestMacOSUtilities(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.workspace = Path(temporary.name)
        self.repository = self.workspace / "park-cam-dev"
        self.repository.mkdir()

        files = (
            "requirements.txt",
            "requirements-dev.txt",
            "utilities/macos/requirements.txt",
            "utilities/macos/check-prerequisites.sh",
            "utilities/macos/setup-development.sh",
            "utilities/raspberrypi/requirements.txt",
        )

        for filename in files:
            destination = self.repository / filename
            destination.parent.mkdir(
                parents=True,
                exist_ok=True,
            )
            shutil.copy2(ROOT / filename, destination)

        subprocess.run(
            ["git", "init", "--quiet", str(self.repository)],
            check=True,
            capture_output=True,
            timeout=30,
        )

        self.checker = (
            self.repository
            / "utilities/macos/check-prerequisites.sh"
        )

        self.setup = (
            self.repository
            / "utilities/macos/setup-development.sh"
        )

        self.venv = self.repository / ".venv"

        self.environment = os.environ.copy()
        self.environment["WAG_PYTHON311"] = sys.executable

    def run_utility(
        self,
        utility,
        *arguments,
        expected=0,
        message=None,
        environment=None,
    ):
        result = subprocess.run(
            ["/bin/bash", str(utility), *arguments],
            cwd=self.workspace,
            env=(
                self.environment
                if environment is None
                else environment
            ),
            capture_output=True,
            text=True,
            timeout=60,
        )

        output = result.stdout + result.stderr

        self.assertEqual(
            result.returncode,
            expected,
            output,
        )

        if message is not None:
            self.assertIn(message, output)

        return output

    def test_checker_help(self):
        self.run_utility(
            self.checker,
            "--help",
            message="Usage:",
        )

    def test_checker_invalid_mode(self):
        self.run_utility(
            self.checker,
            "--invalid",
            expected=2,
        )

    def test_checker_extra_argument(self):
        self.run_utility(
            self.checker,
            "--bootstrap",
            "extra",
            expected=2,
        )

    def test_checker_bootstrap_without_venv(self):
        self.run_utility(
            self.checker,
            "--bootstrap",
            message="RESULT: PASS",
        )
        self.assertFalse(self.venv.exists())

    def test_checker_development_without_venv(self):
        self.run_utility(
            self.checker,
            "--development",
            expected=1,
            message="not established",
        )

    def test_checker_missing_python(self):
        environment = self.environment.copy()
        environment["WAG_PYTHON311"] = str(
            self.workspace / "missing-python"
        )

        self.run_utility(
            self.checker,
            "--bootstrap",
            expected=1,
            message="interpreter not found",
            environment=environment,
        )

    def test_checker_incompatible_python(self):
        executable = self.workspace / "wrong-python"
        executable.write_text(
            "#!/bin/bash\nexit 1\n",
            encoding="utf-8",
        )
        executable.chmod(0o755)

        environment = self.environment.copy()
        environment["WAG_PYTHON311"] = str(executable)

        self.run_utility(
            self.checker,
            "--bootstrap",
            expected=1,
            message="not Python 3.11",
            environment=environment,
        )

    def test_checker_missing_requirements(self):
        (self.repository / "requirements-dev.txt").unlink()

        self.run_utility(
            self.checker,
            "--bootstrap",
            expected=1,
            message="requirements-dev.txt missing",
        )

    def link_existing_venv(self):
        self.venv.symlink_to(
            Path(sys.prefix),
            target_is_directory=True,
        )

    def test_checker_matching_dependencies(self):
        self.link_existing_venv()

        self.run_utility(
            self.checker,
            "--development",
            message="RESULT: PASS",
        )

    def test_checker_duplicate_dependency(self):
        self.link_existing_venv()

        with (self.repository / "requirements.txt").open(
            "a", encoding="utf-8"
        ) as stream:
            stream.write("\nboto3==1.26.27\n")

        self.run_utility(
            self.checker,
            "--development",
            expected=1,
            message="Duplicate application requirement",
        )

    def test_checker_unsupported_requirement(self):
        self.link_existing_venv()

        (self.repository / "requirements.txt").write_text(
            "boto3>=1.26.27\n",
            encoding="utf-8",
        )

        self.run_utility(
            self.checker,
            "--development",
            expected=1,
            message="Unsupported application requirement",
        )

    def test_checker_dependency_mismatch(self):
        self.link_existing_venv()

        (self.repository / "requirements.txt").write_text(
            "boto3==0.0.0\n",
            encoding="utf-8",
        )

        self.run_utility(
            self.checker,
            "--development",
            expected=1,
            message="dependency version mismatch",
        )

    def test_checker_empty_requirements(self):
        self.link_existing_venv()

        (self.repository / "requirements.txt").write_text(
            "# No dependencies\n",
            encoding="utf-8",
        )

        self.run_utility(
            self.checker,
            "--development",
            expected=1,
            message="No application requirements declared",
        )

    def test_setup_help(self):
        self.run_utility(
            self.setup,
            "--help",
            message="Usage:",
        )

    def test_setup_invalid_mode(self):
        self.run_utility(
            self.setup,
            "--invalid",
            expected=2,
        )

    def test_setup_extra_argument(self):
        self.run_utility(
            self.setup,
            "--check",
            "extra",
            expected=2,
        )

    def test_setup_check_does_not_create_venv(self):
        self.run_utility(
            self.setup,
            "--check",
            expected=1,
            message="has not been created",
        )

        self.assertFalse(self.venv.exists())

    def test_setup_preserves_existing_file(self):
        self.venv.write_text(
            "preserve",
            encoding="utf-8",
        )

        self.run_utility(
            self.setup,
            "--setup",
            expected=1,
            message="environment is incomplete",
        )

        self.assertEqual(
            self.venv.read_text(encoding="utf-8"),
            "preserve",
        )

    def test_setup_preserves_incomplete_venv(self):
        self.venv.mkdir()

        sentinel = self.venv / "sentinel"
        sentinel.write_text("preserve", encoding="utf-8")

        self.run_utility(
            self.setup,
            "--setup",
            expected=1,
            message="environment is incomplete",
        )

        self.assertEqual(
            sentinel.read_text(encoding="utf-8"),
            "preserve",
        )

    def test_setup_preserves_incompatible_venv(self):
        (self.venv / "bin").mkdir(parents=True)

        configuration = self.venv / "pyvenv.cfg"
        configuration.write_text(
            "synthetic environment",
            encoding="utf-8",
        )

        executable = self.venv / "bin/python"
        executable.write_text(
            "#!/bin/bash\nexit 1\n",
            encoding="utf-8",
        )
        executable.chmod(0o755)

        self.run_utility(
            self.setup,
            "--setup",
            expected=1,
            message="not isolated Python 3.11",
        )

        self.assertEqual(
            configuration.read_text(encoding="utf-8"),
            "synthetic environment",
        )
        self.assertTrue(executable.is_file())

    def test_setup_rejects_symbolic_link(self):
        external = self.workspace / "external"
        external.mkdir()

        sentinel = external / "sentinel"
        sentinel.write_text("preserve", encoding="utf-8")

        self.venv.symlink_to(
            external,
            target_is_directory=True,
        )

        self.run_utility(
            self.setup,
            "--setup",
            expected=1,
            message="symbolic link",
        )

        self.assertTrue(self.venv.is_symlink())
        self.assertEqual(
            sentinel.read_text(encoding="utf-8"),
            "preserve",
        )

    def test_setup_rejects_dangling_symbolic_link(self):
        external = self.workspace / "missing-external"

        self.venv.symlink_to(
            external,
            target_is_directory=True,
        )

        self.run_utility(
            self.setup,
            "--setup",
            expected=1,
            message="symbolic link",
        )

        self.assertTrue(self.venv.is_symlink())
        self.assertFalse(external.exists())

    def test_setup_missing_checker(self):
        self.checker.unlink()

        self.run_utility(
            self.setup,
            "--setup",
            expected=1,
            message="Prerequisite checker unavailable",
        )

        self.assertFalse(self.venv.exists())


if __name__ == "__main__":
    unittest.main()
