import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from applicationConfig import (
    ApplicationConfigurationError,
    loadApplicationConfig
)


class TestApplicationConfigLoading(unittest.TestCase):

    def setUp(self):
        self.tempDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempDirectory.cleanup)

        self.baseDirectory = Path(self.tempDirectory.name)

        patcher = patch(
            "applicationConfig.BASE_DIRECTORY",
            self.baseDirectory
        )

        patcher.start()
        self.addCleanup(patcher.stop)

        self.config = {
            "environment": "development"
        }

    def writeConfig(self, filename, content):
        path = self.baseDirectory / filename

        path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        path.write_text(
            json.dumps(content),
            encoding="utf-8"
        )

        return path

    def test_default_configuration_path(self):
        self.writeConfig("config.json", self.config)

        self.assertEqual(
            loadApplicationConfig(),
            self.config
        )

    def test_relative_configuration_path(self):
        self.writeConfig(
            "custom/settings.json",
            self.config
        )

        self.assertEqual(
            loadApplicationConfig("custom/settings.json"),
            self.config
        )

    def test_absolute_configuration_path(self):
        path = self.writeConfig(
            "custom.json",
            self.config
        )

        self.assertEqual(
            loadApplicationConfig(path),
            self.config
        )

    def test_missing_configuration_file(self):
        with self.assertRaises(ApplicationConfigurationError):
            loadApplicationConfig()

    def test_invalid_json(self):
        path = self.baseDirectory / "config.json"
        path.write_text("{invalid json", encoding="utf-8")

        with self.assertRaises(ApplicationConfigurationError):
            loadApplicationConfig()

    def test_empty_configuration_file(self):
        path = self.baseDirectory / "config.json"
        path.write_text("", encoding="utf-8")

        with self.assertRaises(ApplicationConfigurationError):
            loadApplicationConfig()

    def test_non_object_configuration(self):
        for value in (None, [], "development", 42, True):
            with self.subTest(value=value):
                self.writeConfig("config.json", value)

                with self.assertRaises(
                    ApplicationConfigurationError
                ):
                    loadApplicationConfig()

    def test_invalid_configuration_path_type(self):
        with self.assertRaises(ApplicationConfigurationError):
            loadApplicationConfig(123)

    def test_directory_instead_of_file(self):
        path = self.baseDirectory / "config.json"
        path.mkdir()

        with self.assertRaises(ApplicationConfigurationError):
            loadApplicationConfig()

    def test_empty_configuration_object(self):
        self.writeConfig("config.json", {})

        self.assertEqual(loadApplicationConfig(), {})

    def test_unicode_configuration(self):
        config = {"description": "Café"}

        self.writeConfig("config.json", config)

        self.assertEqual(
            loadApplicationConfig(),
            config
        )

    def test_invalid_utf8_configuration(self):
        path = self.baseDirectory / "config.json"
        path.write_bytes(b"\xff\xfe\xff")

        with self.assertRaises(ApplicationConfigurationError):
            loadApplicationConfig()

    def test_error_does_not_expose_file_contents(self):
        path = self.baseDirectory / "config.json"

        path.write_text(
            "{synthetic-secret-value",
            encoding="utf-8"
        )

        with self.assertRaises(
            ApplicationConfigurationError
        ) as result:
            loadApplicationConfig()

        self.assertNotIn(
            "synthetic-secret-value",
            str(result.exception)
        )


class TestEnvironmentValidation(unittest.TestCase):

    def setUp(self):
        self.config = {
            "environment": "development",
            "aws": {
                "profile": "dogpark-dev",
                "bucket": "whitefish-dog-park-cam-dev",
                "enabled": True
            }
        }

        patcher = patch(
            "applicationConfig.BASE_DIRECTORY",
            Path("/test/park-cam-dev")
        )

        patcher.start()
        self.addCleanup(patcher.stop)

    def validate(self):
        from applicationConfig import validateEnvironment
        return validateEnvironment(self.config)

    def configureProduction(self):
        self.config["environment"] = "production"
        self.config["aws"]["bucket"] = "whitefish-dog-park-cam"
        self.config["aws"]["profile"] = "test-production"

    def test_valid_development(self):
        self.assertEqual(self.validate(), "development")

    def test_development_aws_disabled(self):
        self.config["aws"]["enabled"] = False
        self.assertEqual(self.validate(), "development")

    def test_missing_environment(self):
        del self.config["environment"]

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_invalid_environment(self):
        for value in (None, "", "testing", "Production", True):
            with self.subTest(value=value):
                self.config["environment"] = value

                with self.assertRaises(ApplicationConfigurationError):
                    self.validate()

    def test_invalid_application_configuration(self):
        from applicationConfig import validateEnvironment

        for value in (None, [], "", 123, True):
            with self.subTest(value=value):
                with self.assertRaises(ApplicationConfigurationError):
                    validateEnvironment(value)

    def test_production_environment_in_development_directory(self):
        self.configureProduction()

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_development_environment_in_production_directory(self):
        with patch(
            "applicationConfig.BASE_DIRECTORY",
            Path("/test/park-cam")
        ):
            with self.assertRaises(ApplicationConfigurationError):
                self.validate()

    def test_unrecognized_checkout_directory(self):
        with patch(
            "applicationConfig.BASE_DIRECTORY",
            Path("/test/unknown")
        ):
            with self.assertRaises(ApplicationConfigurationError):
                self.validate()

    def test_production_bucket_in_development(self):
        self.config["aws"]["bucket"] = "whitefish-dog-park-cam"

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_wrong_bucket_with_aws_disabled(self):
        self.config["aws"]["enabled"] = False
        self.config["aws"]["bucket"] = "whitefish-dog-park-cam"

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_wrong_development_profile(self):
        self.config["aws"]["profile"] = "default"

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_missing_aws_configuration(self):
        del self.config["aws"]

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_invalid_aws_configuration(self):
        for value in (None, [], "", 123, True):
            with self.subTest(value=value):
                self.config["aws"] = value

                with self.assertRaises(ApplicationConfigurationError):
                    self.validate()

    def test_invalid_aws_enabled_setting(self):
        for value in (None, 0, 1, "true", []):
            with self.subTest(value=value):
                self.config["aws"]["enabled"] = value

                with self.assertRaises(ApplicationConfigurationError):
                    self.validate()

    def test_missing_aws_enabled_setting(self):
        del self.config["aws"]["enabled"]

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_invalid_aws_profile(self):
        for value in (None, "", "   ", 123, True):
            with self.subTest(value=value):
                self.config["aws"]["profile"] = value

                with self.assertRaises(ApplicationConfigurationError):
                    self.validate()

    def test_valid_production(self):
        self.configureProduction()

        with patch(
            "applicationConfig.BASE_DIRECTORY",
            Path("/test/park-cam")
        ):
            self.assertEqual(self.validate(), "production")

    def test_production_requires_aws(self):
        self.configureProduction()
        self.config["aws"]["enabled"] = False

        with patch(
            "applicationConfig.BASE_DIRECTORY",
            Path("/test/park-cam")
        ):
            with self.assertRaises(ApplicationConfigurationError):
                self.validate()

    def test_development_profile_in_production(self):
        self.configureProduction()
        self.config["aws"]["profile"] = "dogpark-dev"

        with patch(
            "applicationConfig.BASE_DIRECTORY",
            Path("/test/park-cam")
        ):
            with self.assertRaises(ApplicationConfigurationError):
                self.validate()

    def test_development_bucket_in_production(self):
        self.configureProduction()
        self.config["aws"]["bucket"] = "whitefish-dog-park-cam-dev"

        with patch(
            "applicationConfig.BASE_DIRECTORY",
            Path("/test/park-cam")
        ):
            with self.assertRaises(ApplicationConfigurationError):
                self.validate()


class TestSubsystemValidation(unittest.TestCase):

    def setUp(self):
        from copy import deepcopy
        from imageProcessor import DEFAULT_IMAGE_PROCESSING_CONFIG

        self.tempDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempDirectory.cleanup)

        self.baseDirectory = (
            Path(self.tempDirectory.name) / "park-cam-dev"
        )
        self.baseDirectory.mkdir()

        fontPath = self.baseDirectory / "test-font.ttf"
        fontPath.touch()

        self.config = {
            "environment": "development",
            "aws": {
                "profile": "dogpark-dev",
                "region": "us-east-2",
                "bucket": "whitefish-dog-park-cam-dev",
                "enabled": False
            },
            "image_processing": deepcopy(
                DEFAULT_IMAGE_PROCESSING_CONFIG
            )
        }

        self.config["image_processing"]["font_path"] = str(
            fontPath
        )

        patcher = patch(
            "applicationConfig.BASE_DIRECTORY",
            self.baseDirectory
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def validate(self):
        from applicationConfig import validateApplicationConfig
        return validateApplicationConfig(self.config)

    def test_valid_configuration(self):
        result = self.validate()
        self.assertEqual(result["environment"], "development")

    def test_aws_disabled_preserved(self):
        self.assertFalse(self.validate()["aws"]["enabled"])

    def test_aws_enabled_preserved(self):
        self.config["aws"]["enabled"] = True
        self.assertTrue(self.validate()["aws"]["enabled"])

    def test_invalid_section_types(self):
        sections = (
            "locking",
            "logging",
            "weather",
            "camera_state",
            "image_processing",
            "telegram"
        )

        for section in sections:
            for value in (None, [], "", 123, True):
                with self.subTest(section=section, value=value):
                    with patch.dict(
                        self.config,
                        {section: value}
                    ):
                        with self.assertRaises(
                            ApplicationConfigurationError
                        ):
                            self.validate()

    def test_locking_enabled_by_default(self):
        self.assertTrue(
            self.validate()["locking"]["enabled"]
        )

    def test_locking_disabled_rejected(self):
        self.config["locking"] = {"enabled": False}

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_invalid_lock_path(self):
        from parkLock import ApplicationLockError

        self.config["locking"] = {"lock_file": ""}

        with self.assertRaises(ApplicationLockError):
            self.validate()

    def test_invalid_aws_timeout(self):
        from publishToAws import AwsPublishingError

        self.config["aws"]["connect_timeout"] = 0

        with self.assertRaises(AwsPublishingError):
            self.validate()

    def test_invalid_aws_region(self):
        from publishToAws import AwsPublishingError

        self.config["aws"]["region"] = ""

        with self.assertRaises(AwsPublishingError):
            self.validate()

    def test_weather_defaults(self):
        from getWeather import DEFAULT_WEATHER_CONFIG

        self.assertEqual(
            self.validate()["weather"],
            DEFAULT_WEATHER_CONFIG
        )

    def test_weather_disabled_preserved(self):
        self.config["weather"] = {"enabled": False}

        self.assertFalse(
            self.validate()["weather"]["enabled"]
        )

    def test_invalid_weather_configuration(self):
        from getWeather import WeatherDataError

        self.config["weather"] = {"read_timeout": -1}

        with self.assertRaises(WeatherDataError):
            self.validate()

    def test_default_image_dimensions(self):
        imageConfig = self.validate()["image_processing"]

        self.assertEqual(imageConfig["output_width"], 1024)
        self.assertEqual(imageConfig["output_height"], 768)

    def test_invalid_image_dimensions(self):
        from imageProcessor import ImageConfigurationError

        self.config["image_processing"]["output_width"] = 0

        with self.assertRaises(ImageConfigurationError):
            self.validate()

    def test_missing_font(self):
        from imageProcessor import ImageConfigurationError

        self.config["image_processing"]["font_path"] = str(
            self.baseDirectory / "missing.ttf"
        )

        with self.assertRaises(ImageConfigurationError):
            self.validate()

    def test_invalid_camera_state_path(self):
        from cameraState import CameraStateError

        self.config["camera_state"] = {"file": ""}

        with self.assertRaises(CameraStateError):
            self.validate()

    def test_camera_state_and_legacy_collision(self):
        from cameraState import CameraStateError

        self.config["camera_state"] = {
            "file": "runtime/shared.json",
            "legacy_file": "runtime/shared.json"
        }

        with self.assertRaises(CameraStateError):
            self.validate()

    def test_default_logging_level(self):
        self.assertEqual(
            self.validate()["logging"]["level"],
            "INFO"
        )

    def test_logging_level_normalized(self):
        self.config["logging"] = {"level": "debug"}

        self.assertEqual(
            self.validate()["logging"]["level"],
            "DEBUG"
        )

    def test_invalid_logging_level(self):
        for value in (None, "", "VERBOSE", 123, True):
            with self.subTest(value=value):
                self.config["logging"] = {"level": value}

                with self.assertRaises(
                    ApplicationConfigurationError
                ):
                    self.validate()

    def test_telegram_disabled_by_default(self):
        self.assertFalse(
            self.validate()["telegram"]["enabled"]
        )

    def test_telegram_enabled_requires_credentials(self):
        self.config["telegram"] = {"enabled": True}

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_telegram_enabled_in_development(self):
        self.config["telegram"] = {
            "enabled": True,
            "bot_token": "123:dummy_token",
            "chat_id": "-100123",
            "failure_threshold": 3,
        }
        result = self.validate()["telegram"]
        self.assertTrue(result["enabled"])
        self.assertEqual(result["chat_id"], -100123)
        self.assertEqual(result["failure_threshold"], 3)

    def test_telegram_invalid_options_do_not_expose_secret(self):
        self.config["telegram"] = {
            "enabled": True, "bot_token": "123:dummy_token", "chat_id": True
        }
        with self.assertRaisesRegex(ApplicationConfigurationError, "^Invalid Telegram chat ID$"):
            self.validate()
        self.config["telegram"]["failure_threshold"] = 0
        with self.assertRaisesRegex(ApplicationConfigurationError, "^Invalid Telegram failure threshold$"):
            self.validate()

    def test_telegram_enabled_in_production(self):
        self.config["environment"] = "production"
        self.config["aws"].update(
            profile="test-production", bucket="whitefish-dog-park-cam",
            enabled=True,
        )
        self.config["telegram"] = {
            "enabled": True,
            "bot_token": "123:dummy_token",
            "chat_id": "-100456",
        }

        with patch("applicationConfig.BASE_DIRECTORY", Path("/test/park-cam")):
            result = self.validate()

        self.assertEqual(result["environment"], "production")
        self.assertTrue(result["telegram"]["enabled"])
        self.assertEqual(result["telegram"]["chat_id"], -100456)
        self.assertEqual(result["telegram"]["failure_threshold"], 2)

    def test_production_telegram_requires_credentials(self):
        self.config["environment"] = "production"
        self.config["aws"].update(
            profile="test-production", bucket="whitefish-dog-park-cam",
            enabled=True,
        )

        cases = (
            (
                {"enabled": True},
                "^Invalid Telegram bot token$"
            ),
            (
                {"enabled": True, "bot_token": "123:dummy_token"},
                "^Invalid Telegram chat ID$"
            ),
        )

        with patch("applicationConfig.BASE_DIRECTORY", Path("/test/park-cam")):
            for settings, message in cases:
                with self.subTest(message=message):
                    self.config["telegram"] = settings
                    with self.assertRaisesRegex(
                        ApplicationConfigurationError, message
                    ):
                        self.validate()

    def test_invalid_telegram_enabled_setting(self):
        for value in (None, 0, 1, "false", []):
            with self.subTest(value=value):
                self.config["telegram"] = {"enabled": value}

                with self.assertRaises(
                    ApplicationConfigurationError
                ):
                    self.validate()

    def test_original_configuration_unchanged(self):
        from copy import deepcopy

        original = deepcopy(self.config)
        self.validate()

        self.assertEqual(self.config, original)

    def test_validated_configuration_is_independent(self):
        result = self.validate()
        result["aws"]["enabled"] = True

        self.assertFalse(self.config["aws"]["enabled"])


class TestRuntimePathValidation(unittest.TestCase):

    def setUp(self):
        self.tempDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempDirectory.cleanup)

        self.baseDirectory = (
            Path(self.tempDirectory.name) / "park-cam-dev"
        ).resolve()

        self.baseDirectory.mkdir()

        for module in ("applicationConfig", "cameraState"):
            patcher = patch(
                f"{module}.BASE_DIRECTORY",
                self.baseDirectory
            )
            patcher.start()
            self.addCleanup(patcher.stop)

        self.config = {
            "locking": {
                "enabled": True,
                "lock_file": "runtime/park-cam.lock"
            },
            "weather": {
                "cache_file": "runtime/lastWeather.json"
            },
            "camera_state": {
                "file": "runtime/cameraState.json",
                "legacy_file": "lastImage.txt"
            }
        }

    def normalize(self):
        from applicationConfig import normalizeRuntimePaths
        return normalizeRuntimePaths(self.config)

    def validate(self):
        from applicationConfig import validateRuntimePaths
        return validateRuntimePaths(self.config)

    def test_relative_lock_path(self):
        result = self.normalize()

        self.assertEqual(
            result["locking"]["lock_file"],
            str(self.baseDirectory / "runtime/park-cam.lock")
        )

    def test_relative_weather_path(self):
        result = self.normalize()

        self.assertEqual(
            result["weather"]["cache_file"],
            str(self.baseDirectory / "runtime/lastWeather.json")
        )

    def test_relative_state_path(self):
        result = self.normalize()

        self.assertEqual(
            result["camera_state"]["file"],
            str(self.baseDirectory / "runtime/cameraState.json")
        )

    def test_relative_legacy_path(self):
        result = self.normalize()

        self.assertEqual(
            result["camera_state"]["legacy_file"],
            str(self.baseDirectory / "lastImage.txt")
        )

    def test_absolute_path_preserved(self):
        path = self.baseDirectory / "custom/weather.json"
        self.config["weather"]["cache_file"] = str(path)

        self.assertEqual(
            self.normalize()["weather"]["cache_file"],
            str(path)
        )

    def test_parent_directory_normalized(self):
        self.config["weather"]["cache_file"] = (
            "runtime/../weather.json"
        )

        self.assertEqual(
            self.normalize()["weather"]["cache_file"],
            str(self.baseDirectory / "weather.json")
        )

    def test_normalization_is_idempotent(self):
        from applicationConfig import normalizeRuntimePaths

        result = self.normalize()

        self.assertEqual(
            normalizeRuntimePaths(result),
            result
        )

    def test_original_configuration_unchanged(self):
        from copy import deepcopy

        original = deepcopy(self.config)
        self.normalize()

        self.assertEqual(self.config, original)

    def test_normalization_creates_no_files(self):
        self.normalize()

        self.assertEqual(
            list(self.baseDirectory.iterdir()),
            []
        )

    def test_valid_runtime_paths(self):
        self.assertEqual(
            self.validate(),
            self.normalize()
        )

    def test_existing_regular_file_accepted(self):
        path = self.baseDirectory / "runtime/lastWeather.json"
        path.parent.mkdir()
        path.write_text("{}", encoding="utf-8")

        self.validate()

        self.assertEqual(
            path.read_text(encoding="utf-8"),
            "{}"
        )

    def test_weather_and_state_collision(self):
        self.config["weather"]["cache_file"] = (
            self.config["camera_state"]["file"]
        )

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_weather_and_lock_collision(self):
        self.config["weather"]["cache_file"] = (
            self.config["locking"]["lock_file"]
        )

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_lock_and_state_collision(self):
        self.config["locking"]["lock_file"] = (
            self.config["camera_state"]["file"]
        )

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_weather_and_legacy_collision(self):
        self.config["weather"]["cache_file"] = "lastImage.txt"

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_protected_configuration_paths(self):
        protected = (
            "config.json",
            ".webcamData.json",
            ".weatherStationData.json",
            "config.example.json",
            ".webcamData.example.json",
            "logs/park-cam.log"
        )

        for filename in protected:
            with self.subTest(filename=filename):
                self.config["weather"]["cache_file"] = filename

                with self.assertRaises(
                    ApplicationConfigurationError
                ):
                    self.validate()

    def test_python_source_collision(self):
        path = self.baseDirectory / "example.py"
        path.touch()

        self.config["weather"]["cache_file"] = "example.py"

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_directory_rejected_as_runtime_file(self):
        path = self.baseDirectory / "runtime"
        path.mkdir()

        self.config["weather"]["cache_file"] = "runtime"

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_relative_and_absolute_collision(self):
        self.config["weather"]["cache_file"] = str(
            self.baseDirectory / "runtime/cameraState.json"
        )

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_normalized_path_collision(self):
        self.config["weather"]["cache_file"] = (
            "runtime/../runtime/cameraState.json"
        )

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_symbolic_link_collision(self):
        target = self.baseDirectory / "config.json"
        target.touch()

        alias = self.baseDirectory / "weather-alias.json"
        alias.symlink_to(target)

        self.config["weather"]["cache_file"] = str(alias)

        with self.assertRaises(ApplicationConfigurationError):
            self.validate()

    def test_validation_creates_no_files(self):
        self.validate()

        self.assertEqual(
            list(self.baseDirectory.iterdir()),
            []
        )

    def test_unified_startup_interface(self):
        from applicationConfig import (
            loadValidatedApplicationConfig
        )

        fontPath = self.baseDirectory / "test-font.ttf"
        fontPath.touch()

        self.config.update({
            "environment": "development",
            "aws": {
                "profile": "dogpark-dev",
                "region": "us-east-2",
                "bucket": "whitefish-dog-park-cam-dev",
                "enabled": False
            },
            "image_processing": {
                "font_path": str(fontPath)
            }
        })

        configPath = self.baseDirectory / "config.json"

        configPath.write_text(
            json.dumps(self.config),
            encoding="utf-8"
        )

        result = loadValidatedApplicationConfig()

        self.assertEqual(
            result["environment"],
            "development"
        )

        self.assertFalse(result["aws"]["enabled"])
        self.assertTrue(result["locking"]["enabled"])

        self.assertEqual(
            result["camera_state"]["file"],
            str(self.baseDirectory / "runtime/cameraState.json")
        )

        self.assertEqual(
            result["image_processing"]["output_width"],
            1024
        )

        self.assertEqual(
            result["image_processing"]["output_height"],
            768
        )


if __name__ == "__main__":
    unittest.main()
