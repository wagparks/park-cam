"""Test shared utility configuration loading and path resolution."""

import json
import os
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from utilities.configuration import (
    UtilityConfigurationError,
    load_configuration,
    resolve_path,
)


class TestUtilityConfiguration(unittest.TestCase):
    """Validate portable and protected configuration loading."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.directory = Path(temporary.name).resolve()
        self.config_path = self.directory / "config.json"

        self.config = {
            "schema_version": 1,
            "example": "test"
        }

        self.write_config(self.config)

    def write_config(self, config):
        self.config_path.write_text(
            json.dumps(config),
            encoding="utf-8"
        )
        self.config_path.chmod(0o600)

    def test_valid_private_configuration(self):
        self.assertEqual(
            load_configuration(self.config_path),
            self.config
        )

    def test_missing_configuration(self):
        with self.assertRaises(UtilityConfigurationError):
            load_configuration(
                self.directory / "missing.json"
            )

    def test_relative_configuration_path_rejected(self):
        with self.assertRaises(UtilityConfigurationError):
            load_configuration("config.json")

    def test_invalid_json(self):
        self.config_path.write_text(
            "{invalid",
            encoding="utf-8"
        )

        with self.assertRaises(UtilityConfigurationError):
            load_configuration(self.config_path)

    def test_invalid_encoding(self):
        self.config_path.write_bytes(b"\xff\xfe\xff")

        with self.assertRaises(UtilityConfigurationError):
            load_configuration(self.config_path)

    def test_non_object_configuration(self):
        for value in ([], None, True, 1, "configuration"):
            with self.subTest(value=value):
                self.write_config(value)

                with self.assertRaises(
                    UtilityConfigurationError
                ):
                    load_configuration(self.config_path)

    def test_missing_schema_version(self):
        self.write_config({})

        with self.assertRaises(UtilityConfigurationError):
            load_configuration(self.config_path)

    def test_invalid_schema_versions(self):
        for version in (0, 2, -1, True, False, "1", 1.0, None):
            with self.subTest(version=version):
                self.write_config({
                    "schema_version": version
                })

                with self.assertRaises(
                    UtilityConfigurationError
                ):
                    load_configuration(self.config_path)

    def test_private_file_permissions(self):
        for mode in (0o644, 0o640, 0o660, 0o666, 0o700, 0o400):
            with self.subTest(mode=oct(mode)):
                self.config_path.chmod(mode)

                with self.assertRaises(
                    UtilityConfigurationError
                ):
                    load_configuration(self.config_path)

    def test_template_permissions_allowed(self):
        self.config_path.chmod(0o644)

        self.assertEqual(
            load_configuration(
                self.config_path,
                private=False
            ),
            self.config
        )

    def test_wrong_owner_rejected(self):
        with patch(
            "utilities.configuration.os.getuid",
            return_value=os.getuid() + 1
        ):
            with self.assertRaisesRegex(
                UtilityConfigurationError,
                "Invalid configuration file owner"
            ):
                load_configuration(self.config_path)

    def test_symbolic_link_rejected(self):
        link = self.directory / "linked.json"
        link.symlink_to(self.config_path)

        with self.assertRaises(UtilityConfigurationError):
            load_configuration(link)

    def test_template_symbolic_link_rejected(self):
        link = self.directory / "linked-template.json"
        link.symlink_to(self.config_path)

        with self.assertRaises(UtilityConfigurationError):
            load_configuration(link, private=False)

    def test_directory_rejected(self):
        with self.assertRaises(UtilityConfigurationError):
            load_configuration(self.directory)

    def test_fifo_rejected_without_blocking(self):
        fifo = self.directory / "configuration.fifo"
        os.mkfifo(fifo, 0o600)

        with self.assertRaises(UtilityConfigurationError):
            load_configuration(fifo)

    def test_configuration_contents_not_exposed(self):
        secret = "synthetic-secret-for-testing"

        self.config_path.write_text(
            '{"password": "' + secret,
            encoding="utf-8"
        )

        with self.assertRaises(
            UtilityConfigurationError
        ) as context:
            load_configuration(self.config_path)

        self.assertNotIn(secret, str(context.exception))

    def test_absolute_path_resolution(self):
        target = self.directory / "application"

        self.assertEqual(
            resolve_path(str(target), self.directory),
            target
        )

    def test_relative_path_resolution(self):
        self.assertEqual(
            resolve_path(
                "runtime/maintenance",
                self.directory
            ),
            self.directory / "runtime/maintenance"
        )

    def test_dynamic_home_resolution(self):
        self.assertEqual(
            resolve_path("~/park-cam", self.directory),
            (Path.home() / "park-cam").resolve()
        )

    def test_alternate_developer_home(self):
        alternate_home = self.directory / "another-developer"

        with patch.dict(
            os.environ,
            {"HOME": str(alternate_home)}
        ):
            self.assertEqual(
                resolve_path("~/park-cam", self.directory),
                alternate_home / "park-cam"
            )

    def test_relative_base_rejected(self):
        with self.assertRaises(UtilityConfigurationError):
            resolve_path("runtime", "relative-base")

    def test_invalid_path_values(self):
        for value in ("", " ", None, True, 123, "bad\x00path"):
            with self.subTest(value=value):
                with self.assertRaises(
                    UtilityConfigurationError
                ):
                    resolve_path(value, self.directory)

    def test_resolution_independent_of_working_directory(self):
        first = self.directory / "first"
        second = self.directory / "second"

        first.mkdir()
        second.mkdir()

        original = Path.cwd()

        try:
            os.chdir(first)
            first_result = resolve_path(
                "runtime/state.json",
                self.directory
            )

            os.chdir(second)
            second_result = resolve_path(
                "runtime/state.json",
                self.directory
            )

        finally:
            os.chdir(original)

        self.assertEqual(first_result, second_result)
        self.assertEqual(
            first_result,
            self.directory / "runtime/state.json"
        )


    def assert_invalid_json_content(self, content):
        self.config_path.write_text(
            content, encoding="utf-8"
        )

        with self.assertRaises(
            UtilityConfigurationError
        ) as context:
            load_configuration(self.config_path)

        return str(context.exception)

    def test_duplicate_top_level_key_rejected(self):
        self.assert_invalid_json_content(
            '{"schema_version":1,"schema_version":1}'
        )

    def test_duplicate_nested_key_rejected(self):
        self.assert_invalid_json_content(
            '{"schema_version":1,"nested":{"a":1,"a":2}}'
        )

    def test_nan_rejected(self):
        self.assert_invalid_json_content(
            '{"schema_version":1,"value":NaN}'
        )

    def test_positive_infinity_rejected(self):
        self.assert_invalid_json_content(
            '{"schema_version":1,"value":Infinity}'
        )

    def test_negative_infinity_rejected(self):
        self.assert_invalid_json_content(
            '{"schema_version":1,"value":-Infinity}'
        )

    def test_sensitive_duplicate_key_not_disclosed(self):
        error = self.assert_invalid_json_content(
            '{"schema_version":1,'
            '"synthetic-secret":1,"synthetic-secret":2}'
        )

        self.assertNotIn("synthetic-secret", error)

    def test_valid_nested_configuration(self):
        self.write_config({
            "schema_version": 1,
            "nested": {"a": 1, "b": 2}
        })

        self.assertEqual(
            load_configuration(self.config_path)["nested"],
            {"a": 1, "b": 2}
        )


if __name__ == "__main__":
    unittest.main()
