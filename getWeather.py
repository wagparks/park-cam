"""Retrieve, validate, cache, and normalize park weather observations.

Retrieve observations from the configured weather API using
bounded connection and read timeouts and configurable retries.

Convert measurements into display units and select the newest
valid observations available from the API or local cache.

Classify observations as fresh, stale, or unavailable. Cached
observations are always classified as stale, even when their
age is within the configured fresh observation threshold.

Persist observations using atomic cache replacement. Recognized
cache persistence and cleanup failures are nonfatal.

Weather retrieval failures normally produce an unavailable
weather result rather than preventing webcam image publication.

The weather API endpoint is private configuration and may
contain authentication credentials. Do not expose it in logs.

The application orchestrator or standalone entry point must
coordinate cache access using the application lock.
"""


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
    """Raised when weather configuration or observations are invalid."""

    pass


def validateWeatherConfig(config):
    """Merge and validate weather retrieval configuration.

    Args:
        config: Application configuration dictionary containing
            optional weather settings.

    Returns:
        A new dictionary containing merged weather settings.

    Raises:
        WeatherDataError: If configuration types, values, or
            observation age limits are invalid.

    Default to enabled retrieval, five-second connection and
    ten-second read timeouts, three attempts, and a two-second
    retry delay.

    Default fresh and maximum cache ages are ten and sixty
    minutes respectively.

    Require positive integer timeout, attempt, and age settings.
    Allow a nonnegative integer retry delay. Boolean values are
    not accepted as integers.

    Require the maximum cache age to be at least the fresh age
    threshold and require a nonempty cache file path.

    Additional configuration fields are retained. Runtime path
    normalization and collision checks are performed separately.

    This function does not contact the weather API or access
    the cache file.
    """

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
    """Retrieve the best available valid weather observations.

    Args:
        config: Optional application configuration dictionary.
            Use default weather settings when None.

    Returns:
        A weather dictionary containing normalized measurements,
        observation timestamp, source, and availability status.

    When retrieval is disabled, return unavailableWeather without
    contacting the API or loading the cache.

    Otherwise retrieve API observations and load valid cached
    observations. Prefer the cache when its timestamp is newer
    than the API observation.

    Save API observations when they are at least as recent as
    the valid cached observations.

    Classify API observations as fresh only when their age is
    within the configured fresh age threshold. Older valid API
    observations and all cached observations are classified
    as stale.

    Return unavailable weather when no acceptable observation
    is available or an Exception occurs during processing.

    Log exception type names rather than potentially sensitive
    raw exception messages.

    This function does not independently acquire the application
    lock. Callers must coordinate cache access and supply normalized
    runtime paths when required.
    """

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
    """Retrieve and validate observations from the weather API.

    Args:
        config: Validated weather configuration dictionary.

    Returns:
        Normalized weather measurements when retrieval succeeds,
        or None after recognized configuration or retrieval failures.

    Read the private .weatherStationData.json file relative to
    the application directory. Obtain the API endpoint from
    its dataRequestEndPoint field.

    Use configured connection and read timeouts, disable HTTP
    redirects, and require HTTP status 200.

    Parse the response and validate observation age before
    accepting the measurements.

    Retry recognized HTTP, network, decoding, measurement, and
    age validation failures using the configured attempt count
    and fixed retry delay.

    Timeouts apply to individual network operations rather than
    a strict overall retrieval deadline.

    Close HTTP responses using a context manager. Do not log
    the private endpoint, response body, or raw network exceptions.

    Unexpected exceptions may propagate to the caller.

    This function does not read or write the weather cache.
    """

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
    """Validate and return a finite numeric weather measurement.

    Args:
        value: Proposed numeric measurement.
        field: Field name used in controlled validation errors.

    Returns:
        The original validated integer or floating-point value.

    Raises:
        WeatherDataError: If the value is Boolean, nonnumeric,
            or nonfinite.

    Extremely large integers may cause numeric conversion errors
    to propagate from the underlying finite-value check.

    Physical measurement ranges are validated separately.
    """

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
    """Normalize weather API observations into display measurements.

    Args:
        data: Decoded weather API response dictionary.

    Returns:
        A dictionary containing the observation timestamp and
        normalized weather measurements.

    Raises:
        WeatherDataError: If required observations or measurements
            are missing or invalid.

    Use the first entry in the nonempty obs list. Require that
    entry to be a dictionary containing finite numeric values.

    Require timestamp, wind_direction, wind_avg, air_temperature,
    feels_like, and precip_accum_local_day measurements.

    Require wind direction between zero and 360 degrees and
    nonnegative wind speed and precipitation.

    Convert temperature and feels-like temperature from Celsius
    to Fahrenheit, rounded to zero decimal places.

    Convert wind speed from meters per second to miles per hour,
    rounded to one decimal place. Convert wind direction to one
    of sixteen compass directions.

    Convert daily precipitation from millimeters to inches,
    rounded to one decimal place.

    Treat UV as optional. Missing or invalid UV measurements
    do not invalidate otherwise acceptable observations.

    Validate the converted measurements before returning them.

    Observation age is checked separately. This function does
    not inspect a separate API-level status field or search
    subsequent observation entries.
    """

    if not isinstance(data, dict):
        raise WeatherDataError("Invalid weather API response")

    observations = data.get("obs")

    if not isinstance(observations, list) or not observations:
        raise WeatherDataError("No weather observations returned")

    observation = observations[0]

    if not isinstance(observation, dict):
        raise WeatherDataError("Invalid weather observation")

    def required(field):
        """Return a required finite numeric observation field.

        Read the named field from the selected observation and
        delegate numeric validation to numericValue.
        """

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
    """Validate normalized API or cached weather measurements.

    Args:
        weather: Dictionary containing normalized display measurements.

    Raises:
        WeatherDataError: If a required measurement or compass
            direction is invalid.

    Require finite temperature, feels-like temperature, wind speed,
    and daily precipitation measurements.

    Require nonnegative wind speed and precipitation and a
    recognized sixteen-point compass direction.

    Normalize missing, negative, or otherwise invalid UV values
    to None. This optional-field normalization modifies the
    supplied dictionary in place.

    Timestamp validation and observation age checks are separate.
    No additional physical temperature or UV upper bounds are
    enforced by this function.
    """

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
    """Return the signed observation age in minutes.

    Args:
        timestamp: Observation timestamp in Unix epoch seconds.

    Returns:
        The difference between current wall-clock time and the
        observation timestamp, expressed in minutes.

    A negative result indicates a future observation timestamp.
    This function does not validate or clamp the result.
    """

    return (time.time() - timestamp) / 60


def validateWeatherAge(weather, config):
    """Validate observation age against configured limits.

    Args:
        weather: Weather dictionary containing an observation timestamp.
        config: Validated weather configuration.

    Returns:
        Observation age in minutes, clamped to zero for accepted
        timestamps slightly ahead of the current clock.

    Raises:
        WeatherDataError: If the timestamp is invalid, more than
            two minutes in the future, or older than the configured
            maximum cache age.

    Apply the maximum age limit to both API and cached observations.

    The fresh age threshold is used separately by getWeather to
    classify accepted observations.

    Age calculations depend on the system wall clock being
    reasonably accurate.
    """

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
    """Synchronize weather cache directory metadata.

    Args:
        directory: Directory path to synchronize.

    Open a directory file descriptor, call fsync, and close
    the descriptor during cleanup.

    Filesystem errors propagate to the caller, which determines
    whether they are fatal.

    Directory synchronization improves persistence but cannot
    guarantee protection against physical storage failure.
    """

    directoryHandle = os.open(
        directory,
        os.O_RDONLY | os.O_DIRECTORY
    )

    try:
        os.fsync(directoryHandle)

    finally:
        os.close(directoryHandle)


def cleanupOrphanedWeatherCacheFiles(config):
    """Remove abandoned weather cache temporary files.

    Args:
        config: Weather configuration containing the cache file path.

    Returns:
        The number of matching temporary files successfully removed.

    Match the cache filename prefix, a nonempty temporary identifier,
    and the .tmp suffix used by saveWeatherCache.

    Skip symbolic links, directories, and unrelated files.

    Synchronize directory metadata after successful removals.
    Treat missing files and recognized cleanup failures as nonfatal.

    Log controlled diagnostic information without exposing
    weather API credentials.

    The caller must hold the application lock and ensure no other
    cache writer is active. File age and process ownership are
    not independently checked.

    This function does not remove the current weather cache or
    attempt to recover observations from temporary files.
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
    """Persist weather observations using atomic file replacement.

    Args:
        weather: Normalized weather observations to serialize.
        config: Weather configuration containing the cache file path.

    Create the parent directory when necessary and write UTF-8
    JSON to a uniquely named temporary file in that directory.

    Reject nonfinite JSON values during serialization. Flush and
    synchronize the temporary file before atomically replacing
    the destination.

    Synchronize directory metadata after replacement and attempt
    to remove the temporary file during cleanup.

    Recognized serialization and filesystem failures are logged
    and treated as nonfatal. The function does not return an
    explicit persistence success indicator.

    A directory synchronization failure can occur after the
    destination has already been replaced.

    The caller must coordinate cache access using the application
    lock. This function does not independently validate the
    observation schema or compare observation timestamps.

    Atomic replacement is not a guarantee against physical
    storage failure.
    """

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
    """Load and validate previously persisted weather observations.

    Args:
        config: Weather configuration containing the cache file
            path and observation age limits.

    Returns:
        A valid normalized weather dictionary, or None when no
        acceptable cache is available.

    Read the UTF-8 JSON cache and require a dictionary containing
    valid measurements and an acceptable observation timestamp.

    Normalize optional UV values during measurement validation.

    Treat a missing cache as normal. Reject malformed, expired,
    or otherwise invalid cached observations without preventing
    normal webcam execution.

    Log recognized errors using exception type names.

    This function does not delete, quarantine, or rewrite an
    invalid cache. Source and availability status are assigned
    separately by getWeather.
    """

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
    """Return a new dictionary representing unavailable weather.

    Set status to unavailable and source, timestamp, and every
    measurement to None.

    Use the same result structure when retrieval is disabled,
    observations are unavailable, or weather processing fails.

    Missing measurements are represented explicitly rather than
    invented as zero-valued observations.
    """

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
    """Convert wind direction into a sixteen-point compass direction.

    Args:
        degrees: Numeric wind direction in degrees.

    Returns:
        The nearest compass direction abbreviation.

    Divide the compass into sixteen equal sectors and offset
    by half a sector before applying modulo 360.

    This makes zero and 360 degrees both represent north.

    The caller is responsible for validating numeric values and
    the permitted input range.
    """

    sector_size = 360 / len(DIRECTIONS)

    adjusted_degrees = (
        degrees + sector_size / 2
    ) % 360

    index = int(adjusted_degrees / sector_size)

    return DIRECTIONS[index]


def runStandaloneWeather():
    """Retrieve and display weather using application locking.

    Load the private config.json file relative to the application
    directory.

    Validate lock configuration and require locking to be enabled.
    Validate and normalize runtime paths before acquiring the
    application lock.

    If another execution holds the lock, log the skipped operation
    and return without retrieving weather or modifying the cache.

    After acquiring the lock, initialize logging, clean abandoned
    weather cache temporary files, retrieve observations, and
    print the resulting dictionary as formatted JSON.

    This entry point does not capture camera images or publish
    objects to AWS. It does not perform the complete webcam
    application configuration validation.

    Configuration, locking, and other unexpected errors may
    propagate to the command-line exception handler.

    An unavailable weather result is still a valid retrieval
    result and does not itself cause a nonzero exit status.
    """

    from applicationConfig import validateRuntimePaths
    from parkLogging import setupLogging
    from parkLock import applicationLock, validateLockConfig

    with open(
        BASE_DIRECTORY / "config.json",
        encoding="utf-8"
    ) as configFile:
        config = json.load(configFile)

    lockConfig = validateLockConfig(config)

    if not lockConfig["enabled"]:
        raise WeatherDataError(
            "Standalone weather execution requires locking"
        )

    config = validateRuntimePaths(config)

    with applicationLock(config) as acquired:

        if not acquired:
            logger.info(
                "Standalone weather retrieval skipped"
            )
            return

        setupLogging(config)

        cleanupOrphanedWeatherCacheFiles(
            config["weather"]
        )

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
