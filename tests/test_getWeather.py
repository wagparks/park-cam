
import json
import tempfile
import time
import unittest

from pathlib import Path
from unittest.mock import MagicMock, mock_open, patch

import requests

from getWeather import (
    getWeather,
    parseWeather,
    WeatherDataError,
    DEFAULT_WEATHER_CONFIG
)


class TestWeatherRetrieval(unittest.TestCase):

    def setUp(self):

        self.tempDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempDirectory.cleanup)

        self.cacheFile = (
            Path(self.tempDirectory.name) / "lastWeather.json"
        )

        self.config = {
            "weather": {
                **DEFAULT_WEATHER_CONFIG,
                "cache_file": str(self.cacheFile)
            }
        }

        self.now = int(time.time())

        self.observation = {
            "timestamp": self.now - 60,
            "air_temperature": 1.8,
            "feels_like": -1.6,
            "wind_direction": 342,
            "wind_avg": 3.3,
            "precip_accum_local_day": 0.0,
            "uv": 0.7
        }

        self.stationConfig = {
            "dataRequestEndPoint": "https://example.invalid/weather"
        }

        self.openMock = patch(
            "getWeather.open",
            mock_open(read_data=json.dumps(self.stationConfig))
        )

        self.openMock.start()
        self.addCleanup(self.openMock.stop)

        self.sleepMock = patch("getWeather.time.sleep")
        self.mockSleep = self.sleepMock.start()
        self.addCleanup(self.sleepMock.stop)

        self.timeMock = patch(
            "getWeather.time.time",
            return_value=self.now
        )

        self.timeMock.start()
        self.addCleanup(self.timeMock.stop)

        self.requestMock = patch("getWeather.requests.get")
        self.mockRequest = self.requestMock.start()
        self.addCleanup(self.requestMock.stop)


    def makeResponse(self, status=200, data=None):

        response = MagicMock()
        response.status_code = status

        if data is None:
            data = {"obs": [self.observation.copy()]}

        response.json.return_value = data

        response.__enter__.return_value = response
        response.__exit__.return_value = False

        return response


    def createCache(self, ageMinutes=1):

        observation = self.observation.copy()

        observation["timestamp"] = (
            self.now - ageMinutes * 60
        )

        weather = parseWeather({"obs": [observation]})

        self.cacheFile.write_text(
            json.dumps(weather),
            encoding="utf-8"
        )

        return weather


    def test_successful_api_response(self):

        self.mockRequest.return_value = self.makeResponse()

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "fresh")
        self.assertEqual(weather["source"], "api")
        self.assertEqual(weather["temperature"], 35.0)
        self.assertEqual(weather["feelsLike"], 29.0)
        self.assertEqual(weather["windSpeed"], 7.4)
        self.assertEqual(weather["windDirection"], "NNW")
        self.assertEqual(weather["precToday"], 0.0)
        self.assertEqual(weather["uv"], 0.7)

        self.assertTrue(self.cacheFile.exists())

        cached = json.loads(self.cacheFile.read_text())

        self.assertEqual(
            cached["timestamp"],
            self.observation["timestamp"]
        )

        self.assertNotIn("status", cached)
        self.assertNotIn("source", cached)

        self.mockRequest.assert_called_once_with(
            self.stationConfig["dataRequestEndPoint"],
            timeout=(5, 10),
            allow_redirects=False
        )

        self.mockSleep.assert_not_called()


    def test_successful_retry(self):

        self.mockRequest.side_effect = [
            requests.exceptions.ReadTimeout(),
            self.makeResponse()
        ]

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "fresh")
        self.assertEqual(self.mockRequest.call_count, 2)
        self.mockSleep.assert_called_once_with(2)


    def test_network_timeout_with_cache(self):

        cached = self.createCache(ageMinutes=5)

        self.mockRequest.side_effect = (
            requests.exceptions.ReadTimeout()
        )

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "stale")
        self.assertEqual(weather["source"], "cache")
        self.assertEqual(
            weather["timestamp"],
            cached["timestamp"]
        )

        self.assertEqual(self.mockRequest.call_count, 3)
        self.assertEqual(self.mockSleep.call_count, 2)


    def test_http_error(self):

        self.mockRequest.return_value = self.makeResponse(
            status=503
        )

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "unavailable")
        self.assertEqual(self.mockRequest.call_count, 3)


    def test_invalid_json(self):

        response = self.makeResponse()
        response.json.side_effect = ValueError("Invalid JSON")

        self.mockRequest.return_value = response

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "unavailable")
        self.assertEqual(self.mockRequest.call_count, 3)


    def test_empty_observations(self):

        self.mockRequest.return_value = self.makeResponse(
            data={"obs": []}
        )

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "unavailable")
        self.assertEqual(self.mockRequest.call_count, 3)


    def test_missing_required_measurement(self):

        del self.observation["air_temperature"]

        self.mockRequest.return_value = self.makeResponse()

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "unavailable")
        self.assertFalse(self.cacheFile.exists())


    def test_missing_optional_uv(self):

        del self.observation["uv"]

        self.mockRequest.return_value = self.makeResponse()

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "fresh")
        self.assertIsNone(weather["uv"])


    def test_invalid_numeric_measurement(self):

        for invalidValue in (
            None, "invalid", True,
            float("nan"), float("inf")
        ):

            with self.subTest(value=invalidValue):

                observation = self.observation.copy()

                observation["air_temperature"] = invalidValue

                with self.assertRaises(WeatherDataError):
                    parseWeather({"obs": [observation]})


    def test_invalid_physical_measurements(self):

        for field, value in (
            ("wind_avg", -1),
            ("wind_direction", 361),
            ("precip_accum_local_day", -1)
        ):

            with self.subTest(field=field):

                observation = self.observation.copy()
                observation[field] = value

                with self.assertRaises(WeatherDataError):
                    parseWeather({"obs": [observation]})


    def test_stale_api_observation(self):

        self.observation["timestamp"] = self.now - 20 * 60

        self.mockRequest.return_value = self.makeResponse()

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "stale")
        self.assertEqual(weather["source"], "api")


    def test_expired_api_observation(self):

        self.observation["timestamp"] = self.now - 61 * 60

        self.mockRequest.return_value = self.makeResponse()

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "unavailable")
        self.assertFalse(self.cacheFile.exists())


    def test_future_observation(self):

        self.observation["timestamp"] = self.now + 180

        self.mockRequest.return_value = self.makeResponse()

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "unavailable")


    def test_future_timestamp_within_tolerance(self):

        self.observation["timestamp"] = self.now + 60

        self.mockRequest.return_value = self.makeResponse()

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "fresh")


    def test_older_api_observation_does_not_replace_cache(self):

        cached = self.createCache(ageMinutes=2)

        self.observation["timestamp"] = self.now - 20 * 60

        self.mockRequest.return_value = self.makeResponse()

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "stale")
        self.assertEqual(weather["source"], "cache")

        self.assertEqual(
            weather["timestamp"],
            cached["timestamp"]
        )

        self.assertEqual(
            json.loads(self.cacheFile.read_text()),
            cached
        )


    def test_corrupted_cache(self):

        self.cacheFile.write_text(
            "invalid JSON",
            encoding="utf-8"
        )

        self.mockRequest.side_effect = (
            requests.exceptions.ReadTimeout()
        )

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "unavailable")


    def test_missing_cache(self):

        self.mockRequest.side_effect = (
            requests.exceptions.ReadTimeout()
        )

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "unavailable")
        self.assertIsNone(weather["timestamp"])
        self.assertIsNone(weather["temperature"])


    def test_expired_cache(self):

        self.createCache(ageMinutes=61)

        self.mockRequest.side_effect = (
            requests.exceptions.ReadTimeout()
        )

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "unavailable")


    def test_cache_write_failure(self):

        self.mockRequest.return_value = self.makeResponse()

        with patch(
            "getWeather.os.replace",
            side_effect=PermissionError()
        ):

            weather = getWeather(self.config)

        self.assertEqual(weather["status"], "fresh")
        self.assertEqual(weather["source"], "api")
        self.assertFalse(self.cacheFile.exists())

        self.assertEqual(
            list(Path(self.tempDirectory.name).iterdir()),
            []
        )


    def test_weather_disabled(self):

        self.config["weather"]["enabled"] = False

        weather = getWeather(self.config)

        self.assertEqual(weather["status"], "unavailable")
        self.mockRequest.assert_not_called()
        self.assertFalse(self.cacheFile.exists())


if __name__ == "__main__":
    unittest.main()
