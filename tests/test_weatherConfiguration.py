import unittest

from getWeather import (
    DEFAULT_WEATHER_CONFIG,
    WeatherDataError,
    validateWeatherConfig
)


class TestWeatherConfiguration(unittest.TestCase):

    def test_default_configuration(self):
        self.assertEqual(
            validateWeatherConfig({}),
            DEFAULT_WEATHER_CONFIG
        )

    def test_defaults_are_not_modified(self):
        result = validateWeatherConfig({})
        result["enabled"] = False
        self.assertTrue(DEFAULT_WEATHER_CONFIG["enabled"])

    def test_partial_override(self):
        result = validateWeatherConfig({
            "weather": {"connect_timeout": 8}
        })
        self.assertEqual(result["connect_timeout"], 8)
        self.assertEqual(
            result["read_timeout"],
            DEFAULT_WEATHER_CONFIG["read_timeout"]
        )

    def test_disabled_weather(self):
        result = validateWeatherConfig({
            "weather": {"enabled": False}
        })
        self.assertFalse(result["enabled"])

    def test_invalid_application_configuration(self):
        for value in (None, [], "", 1, True):
            with self.subTest(value=value):
                with self.assertRaises(WeatherDataError):
                    validateWeatherConfig(value)

    def test_invalid_weather_section(self):
        for value in (None, [], "", 1, True):
            with self.subTest(value=value):
                with self.assertRaises(WeatherDataError):
                    validateWeatherConfig({"weather": value})

    def test_invalid_enabled_setting(self):
        for value in (None, 0, 1, "true", [], {}):
            with self.subTest(value=value):
                with self.assertRaises(WeatherDataError):
                    validateWeatherConfig({
                        "weather": {"enabled": value}
                    })

    def test_invalid_positive_integer_fields(self):
        fields = (
            "connect_timeout",
            "read_timeout",
            "max_attempts",
            "max_fresh_age_minutes",
            "max_cache_age_minutes"
        )

        for field in fields:
            for value in (0, -1, True, False, 1.5, "5", None):
                with self.subTest(field=field, value=value):
                    with self.assertRaises(WeatherDataError):
                        validateWeatherConfig({
                            "weather": {field: value}
                        })

    def test_positive_integer_overrides(self):
        result = validateWeatherConfig({
            "weather": {
                "connect_timeout": 8,
                "read_timeout": 12,
                "max_attempts": 4,
                "max_fresh_age_minutes": 15,
                "max_cache_age_minutes": 90
            }
        })

        self.assertEqual(result["connect_timeout"], 8)
        self.assertEqual(result["read_timeout"], 12)
        self.assertEqual(result["max_attempts"], 4)
        self.assertEqual(result["max_fresh_age_minutes"], 15)
        self.assertEqual(result["max_cache_age_minutes"], 90)

    def test_zero_retry_delay(self):
        result = validateWeatherConfig({
            "weather": {"retry_delay": 0}
        })
        self.assertEqual(result["retry_delay"], 0)

    def test_positive_retry_delay(self):
        result = validateWeatherConfig({
            "weather": {"retry_delay": 5}
        })
        self.assertEqual(result["retry_delay"], 5)

    def test_invalid_retry_delay(self):
        for value in (-1, True, False, 1.5, "2", None):
            with self.subTest(value=value):
                with self.assertRaises(WeatherDataError):
                    validateWeatherConfig({
                        "weather": {"retry_delay": value}
                    })

    def test_cache_age_less_than_fresh_age(self):
        with self.assertRaises(WeatherDataError):
            validateWeatherConfig({
                "weather": {
                    "max_fresh_age_minutes": 20,
                    "max_cache_age_minutes": 10
                }
            })

    def test_equal_cache_and_fresh_age(self):
        result = validateWeatherConfig({
            "weather": {
                "max_fresh_age_minutes": 20,
                "max_cache_age_minutes": 20
            }
        })
        self.assertEqual(result["max_cache_age_minutes"], 20)

    def test_invalid_cache_path(self):
        for value in (None, "", "   ", 123, True, [], {}):
            with self.subTest(value=value):
                with self.assertRaises(WeatherDataError):
                    validateWeatherConfig({
                        "weather": {"cache_file": value}
                    })

    def test_relative_cache_path(self):
        result = validateWeatherConfig({
            "weather": {
                "cache_file": "runtime/customWeather.json"
            }
        })
        self.assertEqual(
            result["cache_file"],
            "runtime/customWeather.json"
        )

    def test_absolute_cache_path(self):
        result = validateWeatherConfig({
            "weather": {
                "cache_file": "/tmp/customWeather.json"
            }
        })
        self.assertEqual(
            result["cache_file"],
            "/tmp/customWeather.json"
        )

    def test_input_configuration_not_modified(self):
        config = {"weather": {"retry_delay": 0}}
        validateWeatherConfig(config)
        self.assertEqual(
            config,
            {"weather": {"retry_delay": 0}}
        )


if __name__ == "__main__":
    unittest.main()
