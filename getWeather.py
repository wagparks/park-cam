
import json
import logging
import math
import os
import tempfile
import time

from pathlib import Path

import requests


logger = logging.getLogger("parkCam.weather")

BASE_DIRECTORY = Path(__file__).resolve().parent

DEFAULT_WEATHER_CONFIG = {
    "enabled": True,
    "connect_timeout": 5,
    "read_timeout": 10,
    "max_attempts": 3,
    "retry_delay": 2,
    "max_fresh_age_minutes": 10,
    "max_cache_age_minutes": 60,
    "cache_file": "runtime/lastWeather.json"
}

DIRECTIONS = (
    "N", "NNE", "NE", "ENE",
    "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW",
    "W", "WNW", "NW", "NNW"
)


class WeatherDataError(RuntimeError):
    pass


def validateWeatherConfig(config):
    """Validate and return merged weather configuration."""

    if not isinstance(config, dict):
        raise WeatherDataError(
            "Invalid application configuration"
        )

    configuredWeather = config.get("weather", {})

    if not isinstance(configuredWeather, dict):
        raise WeatherDataError(
            "Invalid weather configuration"
        )

    weatherConfig = DEFAULT_WEATHER_CONFIG.copy()
    weatherConfig.update(configuredWeather)

    if type(weatherConfig["enabled"]) is not bool:
        raise WeatherDataError(
            "Invalid weather enabled setting"
        )

    positiveFields = (
        "connect_timeout",
        "read_timeout",
        "max_attempts",
        "max_fresh_age_minutes",
        "max_cache_age_minutes"
    )

    for field in positiveFields:
        value = weatherConfig[field]

        if type(value) is not int or value <= 0:
            raise WeatherDataError(
                f"Invalid weather configuration: {field}"
            )

    retryDelay = weatherConfig["retry_delay"]

    if type(retryDelay) is not int or retryDelay < 0:
        raise WeatherDataError(
            "Invalid weather retry delay"
        )

    if (
        weatherConfig["max_cache_age_minutes"]
        < weatherConfig["max_fresh_age_minutes"]
    ):
        raise WeatherDataError(
            "Weather cache age limit is less than fresh age limit"
        )

    cacheFile = weatherConfig["cache_file"]

    if not isinstance(cacheFile, str) or not cacheFile.strip():
        raise WeatherDataError(
            "Invalid weather cache file path"
        )

    return weatherConfig


def getWeather(config=None):
    """Retrieve weather or fall back to cached observations."""

    try:
        weatherConfig = validateWeatherConfig(
            {} if config is None else config
        )

        if not weatherConfig["enabled"]:
            logger.info("Weather retrieval disabled")
            return unavailableWeather()

        weather = fetchWeather(weatherConfig)
        cachedWeather = loadWeatherCache(weatherConfig)

        if weather is not None:

            # Do not replace newer cached observations
            # with older observations from the API.
            if (
                cachedWeather is not None
                and cachedWeather["timestamp"] > weather["timestamp"]
            ):
                logger.warning(
                    "API returned observations older than cache"
                )
                weather = cachedWeather
                source = "cache"
            else:
                saveWeatherCache(weather, weatherConfig)
                source = "api"

        elif cachedWeather is not None:
            weather = cachedWeather
            source = "cache"

        else:
            logger.warning("Weather observations unavailable")
            return unavailableWeather()

        age = validateWeatherAge(weather, weatherConfig)

        weather["status"] = (
            "fresh"
            if source == "api"
            and age <= weatherConfig["max_fresh_age_minutes"]
            else "stale"
        )

        weather["source"] = source

        logger.info(
            "Weather source: %s; status: %s; age: %.1f minutes",
            source,
            weather["status"],
            age
        )

        return weather

    except Exception as error:
        logger.error(
            "Weather processing failed: %s",
            type(error).__name__
        )

        return unavailableWeather()


def fetchWeather(config):
    """Retrieve and validate observations from the weather API."""

    try:
        with open(
            BASE_DIRECTORY / ".weatherStationData.json",
            encoding="utf-8"
        ) as dataFile:
            stationData = json.load(dataFile)

        endpoint = stationData["dataRequestEndPoint"]

    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.error(
            "Weather station configuration error: %s",
            type(error).__name__
        )
        return None

    for attempt in range(1, config["max_attempts"] + 1):

        startTime = time.monotonic()

        logger.info(
            "Weather retrieval attempt %d of %d",
            attempt,
            config["max_attempts"]
        )

        try:
            with requests.get(
                endpoint,
                timeout=(
                    config["connect_timeout"],
                    config["read_timeout"]
                ),
                allow_redirects=False
            ) as response:

                logger.debug(
                    "Weather station HTTP status: %d",
                    response.status_code
                )

                if response.status_code != 200:
                    raise WeatherDataError(
                        f"Unexpected HTTP status: {response.status_code}"
                    )

                data = response.json()

            weather = parseWeather(data)

            validateWeatherAge(weather, config)

            logger.debug(
                "Weather retrieval completed in %.2f seconds",
                time.monotonic() - startTime
            )

            return weather

        except WeatherDataError as error:
            logger.warning(
                "Weather retrieval attempt %d failed: %s",
                attempt,
                error
            )

        except (
            requests.RequestException,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            OverflowError
        ) as error:

            # Do not log raw exceptions because they
            # could contain the weather API token.
            logger.warning(
                "Weather retrieval attempt %d failed: %s",
                attempt,
                type(error).__name__
            )

        if attempt < config["max_attempts"]:
            logger.debug(
                "Retrying weather retrieval in %s seconds",
                config["retry_delay"]
            )
            time.sleep(config["retry_delay"])

    logger.warning("All weather retrieval attempts failed")

    return None


def numericValue(value, field):
    """Validate a numeric weather measurement."""

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise WeatherDataError(
            f"Invalid numeric weather field: {field}"
        )

    return value


def parseWeather(data):
    """Validate API observations and convert to display units."""

    if not isinstance(data, dict):
        raise WeatherDataError("Invalid weather API response")

    observations = data.get("obs")

    if not isinstance(observations, list) or not observations:
        raise WeatherDataError("No weather observations returned")

    observation = observations[0]

    if not isinstance(observation, dict):
        raise WeatherDataError("Invalid weather observation")

    def required(field):
        return numericValue(observation.get(field), field)

    windDirection = required("wind_direction")
    windSpeed = required("wind_avg")
    precipitation = required("precip_accum_local_day")

    if not 0 <= windDirection <= 360:
        raise WeatherDataError("Invalid wind direction")

    if windSpeed < 0:
        raise WeatherDataError("Invalid wind speed")

    if precipitation < 0:
        raise WeatherDataError("Invalid precipitation")

    weather = {
        "timestamp": required("timestamp"),

        "windDirection": degrees2cardinal(windDirection),

        "windSpeed": round(
            windSpeed * 2.23694, 1
        ),

        "temperature": round(
            required("air_temperature") * 9 / 5 + 32, 0
        ),

        "precToday": round(
            precipitation / 25.4, 1
        ),

        "feelsLike": round(
            required("feels_like") * 9 / 5 + 32, 0
        ),

        "uv": None
    }

    try:
        weather["uv"] = round(required("uv"), 1)
    except WeatherDataError:
        logger.debug("Optional UV measurement unavailable")

    validateWeatherMeasurements(weather)

    return weather


def validateWeatherMeasurements(weather):
    """Validate converted or cached weather measurements."""

    for field in (
        "temperature",
        "feelsLike",
        "windSpeed",
        "precToday"
    ):
        numericValue(weather.get(field), field)

    if weather["windSpeed"] < 0:
        raise WeatherDataError("Invalid wind speed")

    if weather["precToday"] < 0:
        raise WeatherDataError("Invalid precipitation")

    if weather.get("windDirection") not in DIRECTIONS:
        raise WeatherDataError("Invalid wind direction")

    uv = weather.get("uv")

    if uv is not None:
        try:
            numericValue(uv, "uv")
            if uv < 0:
                weather["uv"] = None
        except WeatherDataError:
            weather["uv"] = None

    weather.setdefault("uv", None)


def getWeatherAge(timestamp):
    """Return the actual observation age in minutes."""

    return (time.time() - timestamp) / 60


def validateWeatherAge(weather, config):
    """Reject expired or invalid observation timestamps."""

    timestamp = numericValue(
        weather.get("timestamp"),
        "timestamp"
    )

    age = getWeatherAge(timestamp)

    if age < -2:
        raise WeatherDataError(
            "Weather observation timestamp is in the future"
        )

    if age > config["max_cache_age_minutes"]:
        raise WeatherDataError(
            "Weather observation has expired"
        )

    return max(age, 0)


def synchronizeWeatherCacheDirectory(directory):
    """Synchronize directory metadata after cache changes."""

    directoryHandle = os.open(
        directory,
        os.O_RDONLY | os.O_DIRECTORY
    )

    try:
        os.fsync(directoryHandle)

    finally:
        os.close(directoryHandle)


def cleanupOrphanedWeatherCacheFiles(config):
    """Remove abandoned cache files under the application lock.

    The caller must ensure no other cache writer is active.
    Cleanup failures are nonfatal.
    """

    removedCount = 0

    try:
        cacheFile = Path(config["cache_file"])
        prefix = f".{cacheFile.name}."

        for candidate in cacheFile.parent.iterdir():

            if not (
                candidate.name.startswith(prefix)
                and candidate.name.endswith(".tmp")
                and len(candidate.name) > len(prefix) + 4
            ):
                continue

            if candidate.is_symlink():
                continue

            if not candidate.is_file():
                continue

            try:
                candidate.unlink()
                removedCount += 1

                logger.debug(
                    "Removed orphaned weather cache file: %s",
                    candidate.name
                )

            except FileNotFoundError:
                continue

            except OSError as error:
                logger.warning(
                    "Unable to remove orphaned weather cache: %s",
                    type(error).__name__
                )

        if removedCount:
            synchronizeWeatherCacheDirectory(
                cacheFile.parent
            )

    except FileNotFoundError:
        pass

    except (OSError, ValueError, TypeError, KeyError) as error:
        logger.warning(
            "Unable to clean temporary weather cache files: %s",
            type(error).__name__
        )

    if removedCount:
        logger.info(
            "Removed %d orphaned weather cache files",
            removedCount
        )

    return removedCount


def saveWeatherCache(weather, config):
    """Save observations using an atomic file replacement."""

    temporaryFile = None

    try:
        cacheFile = Path(config["cache_file"])

        cacheFile.parent.mkdir(
            mode=0o700,
            parents=True,
            exist_ok=True
        )

        with tempfile.NamedTemporaryFile(
            mode="w",
            dir=cacheFile.parent,
            prefix=f".{cacheFile.name}.",
            suffix=".tmp",
            delete=False,
            encoding="utf-8"
        ) as file:

            temporaryFile = Path(file.name)

            json.dump(
                weather,
                file,
                indent=4,
                allow_nan=False
            )

            file.flush()
            os.fsync(file.fileno())

        os.replace(temporaryFile, cacheFile)

        synchronizeWeatherCacheDirectory(
            cacheFile.parent
        )

        logger.debug("Weather cache saved")

    except (OSError, ValueError, TypeError) as error:
        logger.warning(
            "Unable to save weather cache: %s",
            type(error).__name__
        )

    finally:
        if temporaryFile is not None:
            try:
                temporaryFile.unlink(missing_ok=True)
            except OSError:
                logger.warning(
                    "Unable to remove temporary weather cache"
                )


def loadWeatherCache(config):
    """Load and validate previously saved observations."""

    try:
        cacheFile = Path(config["cache_file"])

        with cacheFile.open(encoding="utf-8") as file:
            weather = json.load(file)

        if not isinstance(weather, dict):
            raise WeatherDataError("Invalid weather cache")

        validateWeatherAge(weather, config)
        validateWeatherMeasurements(weather)

        logger.debug("Valid weather cache available")

        return weather

    except FileNotFoundError:
        logger.debug("No weather cache available")

    except (
        OSError,
        ValueError,
        TypeError,
        OverflowError,
        WeatherDataError
    ) as error:

        logger.warning(
            "Weather cache rejected: %s",
            type(error).__name__
        )

    return None


def unavailableWeather():
    """Return a consistent result when weather is unavailable."""

    return {
        "status": "unavailable",
        "source": None,
        "timestamp": None,
        "temperature": None,
        "feelsLike": None,
        "windSpeed": None,
        "windDirection": None,
        "precToday": None,
        "uv": None
    }


def degrees2cardinal(degrees):
    """Convert wind direction in degrees to cardinal direction."""

    sector_size = 360 / len(DIRECTIONS)

    adjusted_degrees = (
        degrees + sector_size / 2
    ) % 360

    index = int(adjusted_degrees / sector_size)

    return DIRECTIONS[index]


def runStandaloneWeather():
    """Retrieve weather while respecting the application lock."""

    from parkLogging import setupLogging
    from parkLock import applicationLock, validateLockConfig

    with open(
        BASE_DIRECTORY / "config.json",
        encoding="utf-8"
    ) as configFile:
        config = json.load(configFile)

    setupLogging(config)

    weatherConfig = validateWeatherConfig(config)
    lockConfig = validateLockConfig(config)

    if not lockConfig["enabled"]:
        raise WeatherDataError(
            "Standalone weather execution requires locking"
        )

    cachePath = Path(weatherConfig["cache_file"])

    if not cachePath.is_absolute():
        cachePath = BASE_DIRECTORY / cachePath

    weatherConfig["cache_file"] = str(cachePath.resolve())

    config["weather"] = weatherConfig

    with applicationLock(config) as acquired:

        if not acquired:
            logger.info(
                "Standalone weather retrieval skipped"
            )
            return

        weatherReport = getWeather(config)

        print(json.dumps(weatherReport, indent=4))


if __name__ == "__main__":
    try:
        runStandaloneWeather()
    except Exception as error:
        logger.error(
            "Standalone weather execution failed: %s",
            type(error).__name__
        )
        raise SystemExit(1) from None
