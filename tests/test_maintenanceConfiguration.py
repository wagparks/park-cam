"""Test Raspberry Pi maintenance configuration and path isolation."""

import json
import os
import tempfile
import unittest

from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from utilities.configuration import UtilityConfigurationError

from utilities.raspberrypi.maintenance_config import (
    load_maintenance_configuration,
    validate_maintenance_configuration,
)


class TestMaintenanceConfiguration(unittest.TestCase):
    """Validate maintenance settings and portable installation paths."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.directory = Path(temporary.name).resolve()
        self.base = self.directory / "controller"

        self.base.mkdir()

        self.config = {
            "schema_version": 1,
            "maintenance": {
                "state_directory": "~/.local/state/park-cam/maintenance",
                "default_duration_minutes": 30,
                "maximum_duration_minutes": 240,
                "drain_timeout_seconds": 180,
                "validation_timeout_seconds": 1500,
                "overdue_check_interval_minutes": 5,
            },
            "applications": {
                "production": {
                    "directory": str(
                        self.directory / "production"
                    ),
                    "configuration": "config.json",
                    "scheduler_command": "snapshot.sh",
                },
                "development": {
                    "directory": str(
                        self.directory / "development"
                    ),
                    "configuration": "config.json",
                    "scheduler_command": (
                        "runtime/scheduled-run.sh"
                    ),
                },
            },
        }

    def validate(self, config=None):
        return validate_maintenance_configuration(
            self.config if config is None else config,
            base_directory=self.base
        )

    def assert_invalid(self, config):
        with self.assertRaises(UtilityConfigurationError):
            self.validate(config)

    def test_valid_configuration(self):
        result = self.validate()

        self.assertEqual(result["schema_version"], 1)

        self.assertEqual(
            result["maintenance"]["default_duration_minutes"],
            30
        )

        self.assertEqual(
            result["maintenance"]["maximum_duration_minutes"],
            240
        )

    def test_input_configuration_not_modified(self):
        original = deepcopy(self.config)

        self.validate()

        self.assertEqual(self.config, original)

    def test_invalid_configuration_objects(self):
        for value in ([], True, 1, "configuration"):
            with self.subTest(value=value):
                self.assert_invalid(value)

    def test_invalid_schema_versions(self):
        for value in (0, 2, True, "1", 1.0, None):
            with self.subTest(value=value):
                candidate = deepcopy(self.config)
                candidate["schema_version"] = value

                self.assert_invalid(candidate)

    def test_missing_required_sections(self):
        for section in ("maintenance", "applications"):
            with self.subTest(section=section):
                candidate = deepcopy(self.config)
                del candidate[section]

                self.assert_invalid(candidate)

    def test_invalid_required_sections(self):
        for section in ("maintenance", "applications"):
            for value in ([], None, True, "invalid"):
                with self.subTest(section=section, value=value):
                    candidate = deepcopy(self.config)
                    candidate[section] = value

                    self.assert_invalid(candidate)

    def test_missing_application_environment(self):
        for environment in ("production", "development"):
            with self.subTest(environment=environment):
                candidate = deepcopy(self.config)
                del candidate["applications"][environment]

                self.assert_invalid(candidate)

    def test_missing_maintenance_settings(self):
        for key in self.config["maintenance"]:
            with self.subTest(key=key):
                candidate = deepcopy(self.config)
                del candidate["maintenance"][key]

                self.assert_invalid(candidate)

    def test_invalid_timing_values(self):
        for key in self.config["maintenance"]:
            if key == "state_directory":
                continue

            for value in (True, False, -1, 0, "30", 30.5, None):
                with self.subTest(key=key, value=value):
                    candidate = deepcopy(self.config)
                    candidate["maintenance"][key] = value

                    self.assert_invalid(candidate)

    def test_timing_upper_limits(self):
        limits = {
            "default_duration_minutes": 1440,
            "maximum_duration_minutes": 1440,
            "drain_timeout_seconds": 900,
            "validation_timeout_seconds": 3600,
            "overdue_check_interval_minutes": 60,
        }

        for key, maximum in limits.items():
            with self.subTest(key=key):
                candidate = deepcopy(self.config)
                candidate["maintenance"][key] = maximum + 1

                self.assert_invalid(candidate)

    def test_validation_timeout_minimum(self):
        candidate = deepcopy(self.config)
        candidate["maintenance"][
            "validation_timeout_seconds"
        ] = 59

        self.assert_invalid(candidate)

    def test_default_duration_exceeds_maximum(self):
        candidate = deepcopy(self.config)
        candidate["maintenance"][
            "default_duration_minutes"
        ] = 241

        self.assert_invalid(candidate)

    def test_equal_default_and_maximum_duration(self):
        candidate = deepcopy(self.config)
        candidate["maintenance"][
            "default_duration_minutes"
        ] = 240

        result = self.validate(candidate)

        self.assertEqual(
            result["maintenance"]["default_duration_minutes"],
            240
        )

    def test_external_home_relative_state_directory(self):
        alternate_home = self.directory / "operator-home"

        with patch.dict(
            os.environ,
            {"HOME": str(alternate_home)}
        ):
            result = self.validate()

        self.assertEqual(
            result["maintenance"]["state_directory"],
            alternate_home / ".local/state/park-cam/maintenance"
        )

    def test_application_relative_configuration_paths(self):
        result = self.validate()

        for environment in ("production", "development"):
            with self.subTest(environment=environment):
                application = result["applications"][environment]

                self.assertEqual(
                    application["configuration"],
                    application["directory"] / "config.json"
                )

    def test_application_relative_scheduler_paths(self):
        result = self.validate()

        self.assertEqual(
            result["applications"]["production"][
                "scheduler_command"
            ],
            self.directory / "production/snapshot.sh"
        )

        self.assertEqual(
            result["applications"]["development"][
                "scheduler_command"
            ],
            self.directory / "development/runtime/scheduled-run.sh"
        )

    def test_dynamic_home_directory(self):
        alternate_home = self.directory / "generic-developer"

        candidate = deepcopy(self.config)

        candidate["applications"]["production"][
            "directory"
        ] = "~/park-cam"

        candidate["applications"]["development"][
            "directory"
        ] = "~/park-cam-dev"

        with patch.dict(
            os.environ,
            {"HOME": str(alternate_home)}
        ):
            result = self.validate(candidate)

        self.assertEqual(
            result["applications"]["production"]["directory"],
            alternate_home / "park-cam"
        )

        self.assertEqual(
            result["applications"]["development"]["directory"],
            alternate_home / "park-cam-dev"
        )

    def test_separate_service_account_directories(self):
        candidate = deepcopy(self.config)

        production = (
            self.directory / "wag-prod/park-cam"
        )

        development = (
            self.directory / "wag-dev/park-cam-dev"
        )

        candidate["applications"]["production"][
            "directory"
        ] = str(production)

        candidate["applications"]["development"][
            "directory"
        ] = str(development)

        result = self.validate(candidate)

        self.assertEqual(
            result["applications"]["production"]["directory"],
            production
        )

        self.assertEqual(
            result["applications"]["development"]["directory"],
            development
        )

    def test_identical_application_directories_rejected(self):
        candidate = deepcopy(self.config)

        candidate["applications"]["development"][
            "directory"
        ] = candidate["applications"]["production"]["directory"]

        self.assert_invalid(candidate)

    def test_nested_application_directories_rejected(self):
        for parent, child in (
            ("production", "development"),
            ("development", "production"),
        ):
            with self.subTest(parent=parent, child=child):
                candidate = deepcopy(self.config)

                parent_directory = Path(
                    candidate["applications"][parent]["directory"]
                )

                candidate["applications"][child][
                    "directory"
                ] = str(parent_directory / "nested")

                self.assert_invalid(candidate)

    def test_symbolic_link_directory_collision(self):
        production = self.directory / "production"
        production.mkdir()

        alias = self.directory / "production-alias"
        alias.symlink_to(production, target_is_directory=True)

        candidate = deepcopy(self.config)

        candidate["applications"]["development"][
            "directory"
        ] = str(alias)

        self.assert_invalid(candidate)

    def test_configuration_path_collision(self):
        candidate = deepcopy(self.config)

        shared = str(self.directory / "shared-config.json")

        for environment in ("production", "development"):
            candidate["applications"][environment][
                "configuration"
            ] = shared

        self.assert_invalid(candidate)

    def test_scheduler_command_collision(self):
        candidate = deepcopy(self.config)

        shared = str(self.directory / "shared-scheduler.sh")

        for environment in ("production", "development"):
            candidate["applications"][environment][
                "scheduler_command"
            ] = shared

        self.assert_invalid(candidate)

    def test_state_directory_collision(self):
        for path in (
            self.base,
            self.directory,
            self.directory / "production",
            self.directory / "development",
            self.directory / "production/config.json",
        ):
            with self.subTest(path=path):
                candidate = deepcopy(self.config)

                candidate["maintenance"][
                    "state_directory"
                ] = str(path)

                self.assert_invalid(candidate)

    def test_missing_application_paths(self):
        for environment in ("production", "development"):
            for key in ("directory", "configuration",
                        "scheduler_command"):
                with self.subTest(environment=environment, key=key):
                    candidate = deepcopy(self.config)

                    del candidate["applications"][environment][key]

                    self.assert_invalid(candidate)

    def test_load_private_configuration(self):
        path = self.directory / "config.json"

        path.write_text(
            json.dumps(self.config),
            encoding="utf-8"
        )

        path.chmod(0o600)

        result = load_maintenance_configuration(
            path,
            base_directory=self.base
        )

        self.assertEqual(result, self.validate())

    def test_load_insecure_configuration_rejected(self):
        path = self.directory / "config.json"

        path.write_text(
            json.dumps(self.config),
            encoding="utf-8"
        )

        path.chmod(0o644)

        with self.assertRaises(UtilityConfigurationError):
            load_maintenance_configuration(
                path,
                base_directory=self.base
            )

    def test_load_public_template(self):
        path = self.directory / "config.example.json"

        path.write_text(
            json.dumps(self.config),
            encoding="utf-8"
        )

        path.chmod(0o644)

        result = load_maintenance_configuration(
            path,
            private=False,
            base_directory=self.base
        )

        self.assertEqual(result, self.validate())


    def assert_state_location_rejected(self, location):
        candidate = deepcopy(self.config)

        candidate["maintenance"]["state_directory"] = (
            str(location)
        )

        self.assert_invalid(candidate)

    def assert_cross_environment_rejected(
        self, environment, other, key
    ):
        candidate = deepcopy(self.config)

        other_directory = Path(
            candidate["applications"][other]["directory"]
        )

        candidate["applications"][environment][key] = str(
            other_directory / "unexpected-file"
        )

        self.assert_invalid(candidate)

    def test_external_persistent_state_directory(self):
        result = self.validate()

        state = result["maintenance"]["state_directory"]

        self.assertTrue(state.is_absolute())

        for application in result["applications"].values():
            directory = application["directory"]

            self.assertNotEqual(state, directory)
            self.assertNotIn(directory, state.parents)
            self.assertNotIn(state, directory.parents)

    def test_state_inside_production_rejected(self):
        self.assert_state_location_rejected(
            self.directory / "production/runtime/maintenance"
        )

    def test_state_inside_development_rejected(self):
        self.assert_state_location_rejected(
            self.directory / "development/runtime/maintenance"
        )

    def test_state_inside_controller_rejected(self):
        self.assert_state_location_rejected(
            self.base / "runtime/maintenance"
        )

    def test_production_configuration_cross_reference(self):
        self.assert_cross_environment_rejected(
            "production", "development", "configuration"
        )

    def test_production_scheduler_cross_reference(self):
        self.assert_cross_environment_rejected(
            "production", "development", "scheduler_command"
        )

    def test_development_configuration_cross_reference(self):
        self.assert_cross_environment_rejected(
            "development", "production", "configuration"
        )

    def test_development_scheduler_cross_reference(self):
        self.assert_cross_environment_rejected(
            "development", "production", "scheduler_command"
        )

    def test_same_environment_file_role_collision(self):
        candidate = deepcopy(self.config)

        production = candidate["applications"]["production"]

        production["scheduler_command"] = (
            production["configuration"]
        )

        self.assert_invalid(candidate)

    def test_cross_environment_file_role_collision(self):
        candidate = deepcopy(self.config)

        shared = str(self.directory / "shared-file")

        candidate["applications"]["production"][
            "scheduler_command"
        ] = shared

        candidate["applications"]["development"][
            "configuration"
        ] = shared

        self.assert_invalid(candidate)

    def test_nested_application_file_collision(self):
        candidate = deepcopy(self.config)

        candidate["applications"]["production"][
            "scheduler_command"
        ] = "config.json/nested"

        self.assert_invalid(candidate)

    def test_alternate_external_state_location(self):
        candidate = deepcopy(self.config)

        alternate = (
            self.directory / "external-state/maintenance"
        )

        candidate["maintenance"]["state_directory"] = (
            str(alternate)
        )

        result = self.validate(candidate)

        self.assertEqual(
            result["maintenance"]["state_directory"],
            alternate
        )


if __name__ == "__main__":
    unittest.main()
