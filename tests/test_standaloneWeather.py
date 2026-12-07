import json
import tempfile
import unittest

from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch, mock_open

from getWeather import (
    runStandaloneWeather,
    WeatherDataError,
    unavailableWeather
)


class TestStandaloneWeather(unittest.TestCase):

    def setUp(self):
        self.tempDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempDirectory.cleanup)

        self.baseDirectory = Path(self.tempDirectory.name)

        self.config = {
            "locking": {"enabled": True},
            "weather": {
                "cache_file": "runtime/lastWeather.json"
            }
        }

        self.acquired = True

        @contextmanager
        def simulatedLock(config):
            yield self.acquired

        self.startPatch(
            "getWeather.BASE_DIRECTORY",
            self.baseDirectory
        )

        self.startPatch(
            "applicationConfig.BASE_DIRECTORY",
            self.baseDirectory
        )

        self.startPatch(
            "cameraState.BASE_DIRECTORY",
            self.baseDirectory
        )

        self.mockCleanup = self.startPatch(
            "getWeather.cleanupOrphanedWeatherCacheFiles"
        )

        self.mockOpen = self.startPatch(
            "getWeather.open",
            mock_open()
        )

        self.mockLogging = self.startPatch(
            "parkLogging.setupLogging"
        )

        self.mockLock = self.startPatch(
            "parkLock.applicationLock",
            side_effect=simulatedLock
        )

        self.mockWeather = self.startPatch(
            "getWeather.getWeather",
            return_value=unavailableWeather()
        )

        self.mockPrint = self.startPatch("builtins.print")

    def startPatch(self, target, *args, **kwargs):
        patcher = patch(target, *args, **kwargs)
        result = patcher.start()
        self.addCleanup(patcher.stop)
        return result

    def runWeather(self):
        self.mockOpen.return_value.read.return_value = (
            json.dumps(self.config)
        )
        runStandaloneWeather()

    def test_configuration_path(self):
        self.runWeather()

        self.mockOpen.assert_called_once_with(
            self.baseDirectory / "config.json",
            encoding="utf-8"
        )

    def test_relative_cache_path_normalized(self):
        self.runWeather()

        config = self.mockWeather.call_args.args[0]

        self.assertEqual(
            config["weather"]["cache_file"],
            str(
                (
                    self.baseDirectory
                    / "runtime/lastWeather.json"
                ).resolve()
            )
        )

    def test_absolute_cache_path_preserved(self):
        cachePath = self.baseDirectory / "customWeather.json"

        self.config["weather"]["cache_file"] = str(cachePath)

        self.runWeather()

        config = self.mockWeather.call_args.args[0]

        self.assertEqual(
            config["weather"]["cache_file"],
            str(cachePath.resolve())
        )

    def test_lock_available(self):
        self.runWeather()

        self.mockLock.assert_called_once()
        self.mockWeather.assert_called_once()
        self.mockPrint.assert_called_once()

    def test_lock_unavailable(self):
        self.acquired = False

        self.runWeather()

        self.mockLock.assert_called_once()
        self.mockWeather.assert_not_called()
        self.mockPrint.assert_not_called()

    def test_locking_disabled(self):
        self.config["locking"]["enabled"] = False

        with self.assertRaises(WeatherDataError):
            self.runWeather()

        self.mockLock.assert_not_called()
        self.mockWeather.assert_not_called()


    def test_cache_and_lock_collision(self):
        from applicationConfig import ApplicationConfigurationError

        self.config["weather"]["cache_file"] = (
            "runtime/park-cam.lock"
        )

        with self.assertRaises(ApplicationConfigurationError):
            self.runWeather()

        self.mockLock.assert_not_called()
        self.mockLogging.assert_not_called()
        self.mockCleanup.assert_not_called()
        self.mockWeather.assert_not_called()

    def test_cache_and_state_collision(self):
        from applicationConfig import ApplicationConfigurationError

        self.config["weather"]["cache_file"] = (
            "runtime/cameraState.json"
        )

        with self.assertRaises(ApplicationConfigurationError):
            self.runWeather()

        self.mockLock.assert_not_called()
        self.mockWeather.assert_not_called()

    def test_cache_and_credentials_collision(self):
        from applicationConfig import ApplicationConfigurationError

        self.config["weather"]["cache_file"] = (
            ".weatherStationData.json"
        )

        with self.assertRaises(ApplicationConfigurationError):
            self.runWeather()

        self.mockLogging.assert_not_called()
        self.mockWeather.assert_not_called()

    def test_cleanup_uses_normalized_weather_config(self):
        self.runWeather()

        config = self.mockWeather.call_args.args[0]

        self.mockCleanup.assert_called_once_with(
            config["weather"]
        )

    def test_no_cleanup_or_logging_when_lock_unavailable(self):
        self.acquired = False

        self.runWeather()

        self.mockCleanup.assert_not_called()
        self.mockLogging.assert_not_called()
        self.mockWeather.assert_not_called()

    def test_execution_order(self):
        events = []

        @contextmanager
        def trackedLock(config):
            events.append("lock")
            try:
                yield True
            finally:
                events.append("unlock")

        self.mockLock.side_effect = trackedLock

        self.mockLogging.side_effect = (
            lambda config: events.append("logging")
        )

        self.mockCleanup.side_effect = (
            lambda config: events.append("cleanup")
        )

        def trackedWeather(config):
            events.append("weather")
            return unavailableWeather()

        self.mockWeather.side_effect = trackedWeather

        self.runWeather()

        self.assertEqual(
            events,
            ["lock", "logging", "cleanup", "weather", "unlock"]
        )


if __name__ == "__main__":
    unittest.main()
