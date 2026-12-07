import json

from pathlib import Path


BASE_DIRECTORY = Path(__file__).resolve().parent


class ApplicationConfigurationError(RuntimeError):
    """Raised when application configuration is invalid."""
    pass


def loadApplicationConfig(configPath=None):
    """Load application configuration from a JSON file."""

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
    """Validate environment and prevent cross-environment execution."""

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
    """Validate application and subsystem configuration."""

    from copy import deepcopy

    from getWeather import validateWeatherConfig
    from parkLock import validateLockConfig
    from cameraState import getStatePaths
    from imageProcessor import validateImageProcessingConfig
    from publishToAws import validateAwsConfig

    validateEnvironment(config)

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

    # Telegram publishing will be implemented in Phase 7.
    telegramConfig = validatedConfig.setdefault("telegram", {})
    telegramEnabled = telegramConfig.get("enabled", False)

    if type(telegramEnabled) is not bool:
        raise ApplicationConfigurationError(
            "Invalid Telegram enabled setting"
        )

    if telegramEnabled:
        raise ApplicationConfigurationError(
            "Telegram publishing is not yet supported"
        )

    telegramConfig["enabled"] = False

    return validatedConfig


def normalizeRuntimePaths(config):
    """Return configuration with absolute runtime file paths."""

    from copy import deepcopy
    from parkLock import validateLockConfig
    from getWeather import validateWeatherConfig
    from cameraState import getStatePaths

    normalizedConfig = deepcopy(config)

    lockConfig = validateLockConfig(normalizedConfig)
    weatherConfig = validateWeatherConfig(normalizedConfig)

    statePath, legacyPath = getStatePaths(normalizedConfig)

    def resolvePath(value):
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
    """Prevent runtime files from sharing protected paths."""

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
    """Load, validate, and normalize application configuration."""

    config = loadApplicationConfig(configPath)

    validatedConfig = validateApplicationConfig(config)

    return validateRuntimePaths(validatedConfig)
