"""Test portable macOS operator configuration and SSH safety."""

import json
import os
import tempfile
import unittest

from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from utilities.configuration import UtilityConfigurationError

from utilities.macos.operator_config import (
    load_operator_configuration,
    validate_operator_configuration,
)


class TestOperatorConfiguration(unittest.TestCase):
    """Validate SSH settings and remote installation paths."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.directory = Path(temporary.name).resolve()

        self.config = {
            "schema_version": 1,
            "ssh": {
                "destination": "wagpark",
                "connect_timeout_seconds": 10,
                "server_alive_interval_seconds": 30,
                "server_alive_count_max": 3,
            },
            "remote": {
                "application_directory": "~/park-cam-dev",
                "python": ".venv/bin/python",
                "controller_module": (
                    "utilities.raspberrypi.maintenance"
                ),
            },
        }

    def validate(self):
        return validate_operator_configuration(self.config)

    def assert_invalid(self, candidate):
        with self.assertRaises(UtilityConfigurationError):
            validate_operator_configuration(candidate)

    def assert_invalid_value(self, section, key, value):
        candidate = deepcopy(self.config)
        candidate[section][key] = value

        self.assert_invalid(candidate)

    def write_config(self, mode=0o600):
        path = self.directory / "config.json"

        path.write_text(
            json.dumps(self.config),
            encoding="utf-8"
        )

        path.chmod(mode)

        return path

    def test_valid_configuration(self):
        self.assertEqual(self.validate(), self.config)

    def test_input_configuration_not_modified(self):
        original = deepcopy(self.config)

        self.validate()

        self.assertEqual(self.config, original)

    def test_invalid_configuration_objects(self):
        for value in (None, [], True, 1, "configuration"):
            with self.subTest(value=value):
                self.assert_invalid(value)

    def test_invalid_schema_versions(self):
        for value in (0, 2, True, "1", 1.0, None):
            with self.subTest(value=value):
                candidate = deepcopy(self.config)
                candidate["schema_version"] = value

                self.assert_invalid(candidate)

    def test_missing_schema_version(self):
        candidate = deepcopy(self.config)
        del candidate["schema_version"]

        self.assert_invalid(candidate)

    def test_missing_required_sections(self):
        for section in ("ssh", "remote"):
            with self.subTest(section=section):
                candidate = deepcopy(self.config)
                del candidate[section]

                self.assert_invalid(candidate)

    def test_invalid_required_sections(self):
        for section in ("ssh", "remote"):
            for value in (None, [], True, "invalid"):
                with self.subTest(section=section, value=value):
                    candidate = deepcopy(self.config)
                    candidate[section] = value

                    self.assert_invalid(candidate)

    def test_missing_required_settings(self):
        for section in ("ssh", "remote"):
            for key in self.config[section]:
                with self.subTest(section=section, key=key):
                    candidate = deepcopy(self.config)
                    del candidate[section][key]

                    self.assert_invalid(candidate)

    def test_valid_ssh_destinations(self):
        for destination in (
            "wagpark",
            "park-server",
            "park.example.org",
            "developer@park-server",
            "developer@192.0.2.10",
            "192.0.2.10",
        ):
            with self.subTest(destination=destination):
                candidate = deepcopy(self.config)
                candidate["ssh"]["destination"] = destination

                result = validate_operator_configuration(
                    candidate
                )

                self.assertEqual(
                    result["ssh"]["destination"],
                    destination
                )

    def test_invalid_ssh_destinations(self):
        for destination in (
            None,
            True,
            "",
            " ",
            "-oProxyCommand=test",
            "-F",
            "host;command",
            "host && command",
            "host|command",
            "host\ncommand",
            "host\rcommand",
            "host name",
            "host$(command)",
            "host`command`",
            "developer@@host",
            "@host",
            "developer@",
            "developer@-host",
            "a" * 256,
        ):
            with self.subTest(destination=destination):
                self.assert_invalid_value(
                    "ssh", "destination", destination
                )

    def test_invalid_ssh_timing_values(self):
        for key in (
            "connect_timeout_seconds",
            "server_alive_interval_seconds",
            "server_alive_count_max",
        ):
            for value in (
                True, False, 0, -1, None, "10", 10.5
            ):
                with self.subTest(key=key, value=value):
                    self.assert_invalid_value(
                        "ssh", key, value
                    )

    def test_ssh_timing_upper_limits(self):
        limits = {
            "connect_timeout_seconds": 120,
            "server_alive_interval_seconds": 300,
            "server_alive_count_max": 10,
        }

        for key, maximum in limits.items():
            with self.subTest(key=key):
                self.assert_invalid_value(
                    "ssh", key, maximum + 1
                )

    def test_ssh_timing_boundary_values(self):
        limits = {
            "connect_timeout_seconds": 120,
            "server_alive_interval_seconds": 300,
            "server_alive_count_max": 10,
        }

        for key, maximum in limits.items():
            for value in (1, maximum):
                with self.subTest(key=key, value=value):
                    candidate = deepcopy(self.config)
                    candidate["ssh"][key] = value

                    result = validate_operator_configuration(
                        candidate
                    )

                    self.assertEqual(
                        result["ssh"][key], value
                    )

    def test_remote_home_path_preserved(self):
        self.assertEqual(
            self.validate()["remote"][
                "application_directory"
            ],
            "~/park-cam-dev"
        )

    def test_remote_absolute_path_preserved(self):
        self.config["remote"]["application_directory"] = (
            "/srv/dogpark/development"
        )

        self.assertEqual(
            self.validate()["remote"][
                "application_directory"
            ],
            "/srv/dogpark/development"
        )

    def test_relative_application_directory_rejected(self):
        for value in ("park-cam-dev", "./park-cam-dev"):
            with self.subTest(value=value):
                self.assert_invalid_value(
                    "remote",
                    "application_directory",
                    value
                )

    def test_remote_relative_python_path_preserved(self):
        self.assertEqual(
            self.validate()["remote"]["python"],
            ".venv/bin/python"
        )

    def test_remote_absolute_python_path_preserved(self):
        self.config["remote"]["python"] = (
            "/usr/bin/python3"
        )

        self.assertEqual(
            self.validate()["remote"]["python"],
            "/usr/bin/python3"
        )

    def test_remote_home_python_path_preserved(self):
        self.config["remote"]["python"] = (
            "~/venv/bin/python"
        )

        self.assertEqual(
            self.validate()["remote"]["python"],
            "~/venv/bin/python"
        )

    def test_invalid_remote_paths(self):
        for key in ("application_directory", "python"):
            for value in (
                None,
                True,
                "",
                " ",
                "/",
                "~/",
                ".",
                "./",
                "/path with spaces",
                "/path;command",
                "/path$(command)",
                "/path`command`",
                "/path\ncommand",
                "/path\x00command",
                "/path*",
                "/path?",
                "/path&command",
                "/" + "a" * 4096,
            ):
                with self.subTest(key=key, value=value):
                    self.assert_invalid_value(
                        "remote", key, value
                    )

    def test_remote_path_traversal_rejected(self):
        for key in ("application_directory", "python"):
            for value in (
                "../application",
                "/srv/../application",
                "~/../application",
                "/srv/application/..",
            ):
                with self.subTest(key=key, value=value):
                    self.assert_invalid_value(
                        "remote", key, value
                    )

    def test_invalid_home_references_rejected(self):
        for key in ("application_directory", "python"):
            for value in (
                "~developer/application",
                "/srv/~/application",
                "~/application/~other",
                "~",
            ):
                with self.subTest(key=key, value=value):
                    self.assert_invalid_value(
                        "remote", key, value
                    )

    def test_unexpected_controller_module_rejected(self):
        for value in (
            None,
            True,
            "",
            "other.module",
            "os",
            "subprocess",
            "utilities.raspberrypi.maintenance;command",
        ):
            with self.subTest(value=value):
                self.assert_invalid_value(
                    "remote", "controller_module", value
                )

    def test_alternate_developer_identity(self):
        self.config["ssh"]["destination"] = (
            "another-developer@park-server"
        )

        result = self.validate()

        self.assertEqual(
            result["ssh"]["destination"],
            "another-developer@park-server"
        )

    def test_independence_from_local_home_directory(self):
        first_home = self.directory / "first-developer"
        second_home = self.directory / "second-developer"

        with patch.dict(
            os.environ, {"HOME": str(first_home)}
        ):
            first = self.validate()

        with patch.dict(
            os.environ, {"HOME": str(second_home)}
        ):
            second = self.validate()

        self.assertEqual(first, second)

        self.assertEqual(
            second["remote"]["application_directory"],
            "~/park-cam-dev"
        )

    def test_future_service_account_installation(self):
        self.config["ssh"]["destination"] = (
            "authorized-operator@park-server"
        )

        self.config["remote"]["application_directory"] = (
            "/home/wag-dev/park-cam-dev"
        )

        result = self.validate()

        self.assertEqual(
            result["remote"]["application_directory"],
            "/home/wag-dev/park-cam-dev"
        )

    def test_load_private_configuration(self):
        path = self.write_config()

        self.assertEqual(
            load_operator_configuration(path),
            self.config
        )

    def test_load_insecure_configuration_rejected(self):
        path = self.write_config(mode=0o644)

        with self.assertRaises(UtilityConfigurationError):
            load_operator_configuration(path)

    def test_load_public_template(self):
        path = self.write_config(mode=0o644)

        self.assertEqual(
            load_operator_configuration(
                path, private=False
            ),
            self.config
        )

    def test_missing_configuration_rejected(self):
        with self.assertRaises(UtilityConfigurationError):
            load_operator_configuration(
                self.directory / "missing.json"
            )


    def assert_valid_python_path(self, value):
        candidate = deepcopy(self.config)
        candidate["remote"]["python"] = value

        result = validate_operator_configuration(candidate)

        self.assertEqual(
            result["remote"]["python"], value
        )

    def test_executable_single_dash_prefix_rejected(self):
        self.assert_invalid_value(
            "remote", "python", "-python"
        )

    def test_executable_double_dash_prefix_rejected(self):
        self.assert_invalid_value(
            "remote", "python", "--help"
        )

    def test_executable_directory_dash_prefix_rejected(self):
        self.assert_invalid_value(
            "remote", "python", "-directory/python"
        )

    def test_executable_single_dash_rejected(self):
        self.assert_invalid_value(
            "remote", "python", "-"
        )

    def test_executable_double_dash_rejected(self):
        self.assert_invalid_value(
            "remote", "python", "--"
        )

    def test_executable_virtual_environment_path(self):
        self.assert_valid_python_path(
            ".venv/bin/python"
        )

    def test_executable_system_python_path(self):
        self.assert_valid_python_path(
            "/usr/bin/python3"
        )

    def test_executable_home_relative_path(self):
        self.assert_valid_python_path(
            "~/venv/bin/python"
        )

    def test_executable_bare_python_name(self):
        self.assert_valid_python_path("python3")

    def test_executable_explicit_relative_path(self):
        self.assert_valid_python_path("./python")

    def test_executable_custom_installation_path(self):
        self.assert_valid_python_path(
            "/opt/dogpark/python-3.11/bin/python"
        )


if __name__ == "__main__":
    unittest.main()
