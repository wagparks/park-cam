"""Shared configuration loading for Dog Park utilities.

Resolve configuration paths independently of the current
working directory and protect private configuration files.

This module performs no network or scheduler operations.
"""

import json
import os
import stat

from pathlib import Path


SUPPORTED_SCHEMA_VERSION = 1


class UtilityConfigurationError(RuntimeError):
    """Raised when utility configuration is invalid."""


def resolve_path(value, base_directory):
    """Resolve a home-relative or base-relative filesystem path."""

    if not isinstance(value, str) or not value.strip():
        raise UtilityConfigurationError("Invalid configuration path")

    if "\x00" in value:
        raise UtilityConfigurationError("Invalid configuration path")

    try:
        path = Path(value).expanduser()
        base = Path(base_directory).expanduser()

        if not base.is_absolute():
            raise UtilityConfigurationError(
                "Base directory must be absolute"
            )

        if not path.is_absolute():
            path = base / path

        return path.resolve()

    except (OSError, RuntimeError, ValueError, TypeError) as error:
        if isinstance(error, UtilityConfigurationError):
            raise

        raise UtilityConfigurationError(
            f"Unable to resolve path: {type(error).__name__}"
        ) from None


def _reject_duplicate_keys(pairs):
    """Reject ambiguous JSON configuration objects."""

    result = {}

    for key, value in pairs:
        if key in result:
            raise UtilityConfigurationError(
                "Duplicate JSON configuration key"
            )

        result[key] = value

    return result


def _reject_json_constant(value):
    """Reject nonstandard JSON numeric constants."""

    raise UtilityConfigurationError(
        "Invalid JSON numeric constant"
    )


def load_configuration(config_path, *, private=True):
    """Load a JSON configuration with a supported schema version.

    Operational configuration must be a regular file owned
    by the current user with permissions set to 0600.

    Templates may be loaded with private=False for validation.
    """

    descriptor = None

    try:
        path = Path(config_path).expanduser()

        if not path.is_absolute():
            raise UtilityConfigurationError(
                "Configuration path must be absolute"
            )

        descriptor = os.open(
            path,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        )

        metadata = os.fstat(descriptor)

        if not stat.S_ISREG(metadata.st_mode):
            raise UtilityConfigurationError(
                "Configuration must be a regular file"
            )

        if private:
            if metadata.st_uid != os.getuid():
                raise UtilityConfigurationError(
                    "Invalid configuration file owner"
                )

            if stat.S_IMODE(metadata.st_mode) != 0o600:
                raise UtilityConfigurationError(
                    "Configuration permissions must be 0600"
                )

        stream = os.fdopen(descriptor, encoding="utf-8")
        descriptor = None

        with stream:
            config = json.load(
                stream,
                object_pairs_hook=_reject_duplicate_keys,
                parse_constant=_reject_json_constant,
            )

    except UtilityConfigurationError:
        raise

    except (OSError, ValueError, TypeError, RuntimeError) as error:
        raise UtilityConfigurationError(
            f"Unable to load configuration: {type(error).__name__}"
        ) from None

    finally:
        if descriptor is not None:
            os.close(descriptor)

    if not isinstance(config, dict):
        raise UtilityConfigurationError(
            "Configuration must be a JSON object"
        )

    version = config.get("schema_version")

    if (
        type(version) is not int
        or version != SUPPORTED_SCHEMA_VERSION
    ):
        raise UtilityConfigurationError(
            "Unsupported configuration schema version"
        )

    return config
