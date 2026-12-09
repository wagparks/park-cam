"""Load and validate environment-specific application configuration.

Centralize configuration validation, subsystem defaults, and runtime
path normalization before application execution begins.

These safeguards reduce accidental environment crossover and file
collisions. They do not replace IAM permissions, filesystem access
controls, or operating system isolation.
"""

import json
import re

from pathlib import Path


BASE_DIRECTORY = Path(__file__).resolve().parent


class ApplicationConfigurationError(RuntimeError):
    """Raised when application configuration is invalid."""
    pass


def loadApplicationConfig(configPath=None):
    """Load application configuration from a JSON file.

    Args:
        configPath: Optional absolute or application-relative file path.
            Defaults to config.json in the application directory.

    Returns:
        The decoded configuration dictionary, without subsystem validation.

    Raises:
        ApplicationConfigurationError: If the file cannot be loaded,
            decoded, or does not contain a JSON object.

    File contents and underlying exception messages are not included
    in configuration loading errors.
    """

    if configPath is None:
        configPath = BASE_DIRECTORY / "config.json"

    try:
        configPath = Path(configPath)

        if not configPath.is_absolute():
            configPath = BASE_DIRECTORY / configPath

        with configPath.open(encoding="utf-8") as file:
            config = json.load(file)

    except (OSError, ValueError, TypeError) as error:
        raise ApplicationConfigurationError(
            "Unable to load application configuration: "
            f"{type(error).__name__}"
        ) from None

    if not isinstance(config, dict):
        raise ApplicationConfigurationError(
            "Application configuration must be an object"
        )

    return config


def validateEnvironment(config):
    """Validate environment and prevent cross-environment execution.

    Require the configured environment, application directory name,
    AWS bucket, publishing flag, and profile to be consistent.

    Development must use the dedicated development profile and bucket.
    Production must use the production bucket, must not use the
    development profile, and must enable AWS publishing.

    Args:
        config: Application configuration dictionary.

    Returns:
        The validated environment name.

    Raises:
        ApplicationConfigurationError: If an environment requirement
            is not satisfied.

    This function does not contact AWS or verify the actual identity
    or permissions associated with the configured profile.
    """

    if not isinstance(config, dict):
        raise ApplicationConfigurationError(
            "Invalid application configuration"
        )

    environment = config.get("environment")

    if environment not in ("development", "production"):
        raise ApplicationConfigurationError(
            "Invalid application environment"
        )

    expectedDirectory = {
        "development": "park-cam-dev",
        "production": "park-cam"
    }[environment]

    if BASE_DIRECTORY.name != expectedDirectory:
        raise ApplicationConfigurationError(
            "Application directory does not match environment"
        )

    awsConfig = config.get("aws")

    if not isinstance(awsConfig, dict):
        raise ApplicationConfigurationError(
            "Invalid AWS configuration"
        )

    expectedBucket = {
        "development": "whitefish-dog-park-cam-dev",
        "production": "whitefish-dog-park-cam"
    }[environment]

    if awsConfig.get("bucket") != expectedBucket:
        raise ApplicationConfigurationError(
            "AWS bucket does not match environment"
        )

    awsEnabled = awsConfig.get("enabled")

    if type(awsEnabled) is not bool:
        raise ApplicationConfigurationError(
            "Invalid AWS enabled setting"
        )

    profile = awsConfig.get("profile")

    if not isinstance(profile, str) or not profile.strip():
        raise ApplicationConfigurationError(
            "Invalid AWS profile"
        )

    if environment == "development":

        if profile != "dogpark-dev":
            raise ApplicationConfigurationError(
                "Invalid development AWS profile"
            )

    else:

        if profile == "dogpark-dev":
            raise ApplicationConfigurationError(
                "Development AWS profile prohibited in production"
            )

        if not awsEnabled:
            raise ApplicationConfigurationError(
                "Production requires AWS publishing"
            )

    return environment


def validateApplicationConfig(config):
    """Validate application and subsystem configuration.

    Validate environment restrictions and configuration section types.
    Apply subsystem validation and defaults to a deep copy of the
    supplied configuration.

    Require application locking, normalize the logging level, and
    validate optional development Telegram notification settings.

    Args:
        config: Application configuration dictionary.

    Returns:
        A validated configuration dictionary without modifying the input.

    Raises:
        ApplicationConfigurationError: If application-level requirements
            are not satisfied.
        Subsystem-specific exceptions: If subsystem validation fails.

    Runtime path collision checks are performed separately.
    Validation does not retrieve camera images or publish to AWS.
    """

    from copy import deepcopy

    from getWeather import validateWeatherConfig
    from parkLock import validateLockConfig
    from cameraState import getStatePaths
    from imageProcessor import validateImageProcessingConfig
    from publishToAws import validateAwsConfig

    environment = validateEnvironment(config)

    validatedConfig = deepcopy(config)

    # Validate configuration section types.
    sections = (
        "aws",
        "locking",
        "logging",
        "weather",
        "camera_state",
        "image_processing",
        "telegram"
    )

    for section in sections:
        if not isinstance(
            validatedConfig.get(section, {}),
            dict
        ):
            raise ApplicationConfigurationError(
                f"Invalid configuration section: {section}"
            )

    # Validate AWS settings even when publishing is disabled.
    validatedConfig["aws"] = validateAwsConfig(
        validatedConfig
    )

    # Application execution always requires locking.
    lockConfig = validateLockConfig(validatedConfig)

    if not lockConfig["enabled"]:
        raise ApplicationConfigurationError(
            "Application execution requires locking"
        )

    validatedConfig["locking"] = lockConfig

    # Validate weather and image processing settings.
    validatedConfig["weather"] = validateWeatherConfig(
        validatedConfig
    )

    validatedConfig["image_processing"] = (
        validateImageProcessingConfig(validatedConfig)
    )

    # Validate camera state configuration.
    getStatePaths(validatedConfig)

    # Validate logging level.
    loggingConfig = validatedConfig.setdefault("logging", {})
    level = loggingConfig.get("level", "INFO")

    if not isinstance(level, str) or level.upper() not in (
        "DEBUG",
        "INFO",
        "WARNING",
        "ERROR",
        "CRITICAL"
    ):
        raise ApplicationConfigurationError(
            "Invalid logging level"
        )

    loggingConfig["level"] = level.upper()

    telegramConfig = validatedConfig.setdefault("telegram", {})
    telegramEnabled = telegramConfig.get("enabled", False)

    if type(telegramEnabled) is not bool:
        raise ApplicationConfigurationError("Invalid Telegram enabled setting")

    failureThreshold = telegramConfig.get("failure_threshold", 2)
    if type(failureThreshold) is not int or failureThreshold < 1:
        raise ApplicationConfigurationError("Invalid Telegram failure threshold")

    if telegramEnabled:
        if environment != "development":
            raise ApplicationConfigurationError(
                "Telegram publishing is currently limited to development"
            )

        botToken = telegramConfig.get("bot_token")
        if not isinstance(botToken, str) or not re.fullmatch(
            r"[0-9]+:[A-Za-z0-9_-]+", botToken
        ):
            raise ApplicationConfigurationError("Invalid Telegram bot token")

        chatId = telegramConfig.get("chat_id")
        if isinstance(chatId, str) and re.fullmatch(r"-?[1-9][0-9]{0,15}", chatId):
            chatId = int(chatId)
        if type(chatId) is not int or not 0 < abs(chatId) < 2**52:
            raise ApplicationConfigurationError("Invalid Telegram chat ID")
        telegramConfig["chat_id"] = chatId

    telegramConfig["enabled"] = telegramEnabled
    telegramConfig["failure_threshold"] = failureThreshold

    return validatedConfig


def normalizeRuntimePaths(config):
    """Return configuration with absolute runtime file paths.

    Normalize lock, weather cache, camera state, and legacy state paths.
    Resolve relative paths against the application directory rather
    than the caller's current working directory.

    Args:
        config: Application configuration dictionary.

    Returns:
        A deep-copied configuration with normalized runtime paths.

    Subsystem validation and path resolution errors may propagate.
    This function does not create runtime files or directories.
    """

    from copy import deepcopy
    from parkLock import validateLockConfig
    from getWeather import validateWeatherConfig
    from cameraState import getStatePaths

    normalizedConfig = deepcopy(config)

    lockConfig = validateLockConfig(normalizedConfig)
    weatherConfig = validateWeatherConfig(normalizedConfig)

    statePath, legacyPath = getStatePaths(normalizedConfig)

    def resolvePath(value):
        """Resolve a path against the application directory.

        Return the resolved absolute path as a string. Absolute input
        paths are retained as the starting point for resolution.
        """

        path = Path(value)

        if not path.is_absolute():
            path = BASE_DIRECTORY / path

        return str(path.resolve())

    lockConfig["lock_file"] = resolvePath(
        lockConfig["lock_file"]
    )

    weatherConfig["cache_file"] = resolvePath(
        weatherConfig["cache_file"]
    )

    normalizedConfig["locking"] = lockConfig
    normalizedConfig["weather"] = weatherConfig

    normalizedConfig["camera_state"] = {
        **normalizedConfig.get("camera_state", {}),
        "file": str(statePath),
        "legacy_file": str(legacyPath)
    }

    return normalizedConfig


def validateRuntimePaths(config):
    """Prevent runtime files from sharing protected paths.

    Normalize runtime paths and reject resolved path collisions
    between runtime files, private configuration, configuration
    templates, application source files, and the primary log file.

    Reject existing runtime paths that are not files.

    Args:
        config: Application configuration dictionary.

    Returns:
        Configuration containing validated, normalized runtime paths.

    Raises:
        ApplicationConfigurationError: If a path collision or invalid
            existing runtime file type is detected.

    Path resolution and subsystem validation errors may also propagate.
    These checks are not a complete filesystem security boundary.
    They do not detect every possible hard-link or path alias conflict.
    """

    normalized = normalizeRuntimePaths(config)

    runtimePaths = {
        "Application lock": Path(
            normalized["locking"]["lock_file"]
        ),
        "Weather cache": Path(
            normalized["weather"]["cache_file"]
        ),
        "Camera state": Path(
            normalized["camera_state"]["file"]
        ),
        "Legacy camera state": Path(
            normalized["camera_state"]["legacy_file"]
        )
    }

    protectedPaths = {
        "Application configuration":
            BASE_DIRECTORY / "config.json",
        "Camera credentials":
            BASE_DIRECTORY / ".webcamData.json",
        "Weather credentials":
            BASE_DIRECTORY / ".weatherStationData.json",
        "Configuration template":
            BASE_DIRECTORY / "config.example.json",
        "Camera configuration template":
            BASE_DIRECTORY / ".webcamData.example.json",
        "Application log":
            BASE_DIRECTORY / "logs/park-cam.log"
    }

    for sourceFile in BASE_DIRECTORY.glob("*.py"):
        protectedPaths[sourceFile.name] = sourceFile

    seenPaths = {
        path.resolve(): name
        for name, path in protectedPaths.items()
    }

    for name, path in runtimePaths.items():

        resolvedPath = path.resolve()

        if resolvedPath in seenPaths:
            raise ApplicationConfigurationError(
                f"File path collision: {name} and "
                f"{seenPaths[resolvedPath]}"
            )

        if resolvedPath.exists() and not resolvedPath.is_file():
            raise ApplicationConfigurationError(
                f"Runtime path is not a file: {name}"
            )

        seenPaths[resolvedPath] = name

    return normalized


def loadValidatedApplicationConfig(configPath=None):
    """Load, validate, and normalize application configuration.

    Provide the application entry point for configuration preparation.

    Args:
        configPath: Optional absolute or application-relative path
            to the application configuration JSON file.

    Returns:
        Validated configuration with normalized runtime paths.

    Configuration loading, subsystem validation, and runtime path
    validation errors propagate to the caller.

    No application execution or external publication is performed.
    """

    config = loadApplicationConfig(configPath)

    validatedConfig = validateApplicationConfig(config)

    return validateRuntimePaths(validatedConfig)
