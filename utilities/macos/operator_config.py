"""Load and validate macOS operator configuration.

Keep remote paths independent of the local developer's
username, home directory, and current working directory.

This module performs no SSH or network operations.
"""

import re

from pathlib import Path, PurePosixPath

from utilities.configuration import (
    UtilityConfigurationError,
    load_configuration,
)


DEFAULT_CONFIG_PATH = (
    Path(__file__).resolve().parent / "config" / "config.json"
)


def _require_object(parent, key):
    """Require a named configuration object."""

    value = parent.get(key)

    if not isinstance(value, dict):
        raise UtilityConfigurationError(
            f"Invalid configuration section: {key}"
        )

    return value


def _require_integer(parent, key, minimum, maximum):
    """Require an integer within the supported range."""

    value = parent.get(key)

    if type(value) is not int or not minimum <= value <= maximum:
        raise UtilityConfigurationError(
            f"Invalid SSH setting: {key}"
        )

    return value


def _validate_destination(value):
    """Validate an SSH alias or username and hostname."""

    if (
        not isinstance(value, str)
        or len(value) > 255
        or not re.fullmatch(
            r"(?:[A-Za-z0-9_][A-Za-z0-9_.-]*@)?"
            r"[A-Za-z0-9][A-Za-z0-9_.-]*",
            value
        )
    ):
        raise UtilityConfigurationError(
            "Invalid SSH destination"
        )

    return value


def _validate_remote_path(value, *, application_directory=False):
    """Validate a remote path without local home expansion."""

    if (
        not isinstance(value, str)
        or not value
        or len(value) > 4096
        or not re.fullmatch(r"[A-Za-z0-9_./~-]+", value)
    ):
        raise UtilityConfigurationError(
            "Invalid remote filesystem path"
        )

    if value.startswith("-"):
        raise UtilityConfigurationError(
            "Remote path must not begin with an option prefix"
        )

    if "~" in value and (
        not value.startswith("~/")
        or "~" in value[2:]
    ):
        raise UtilityConfigurationError(
            "Invalid remote home directory reference"
        )

    if ".." in PurePosixPath(value).parts:
        raise UtilityConfigurationError(
            "Remote path traversal is not permitted"
        )

    if application_directory and not (
        value.startswith("/")
        or value.startswith("~/")
    ):
        raise UtilityConfigurationError(
            "Remote application directory must be "
            "absolute or home-relative"
        )

    if value in ("/", "~/", ".", "./"):
        raise UtilityConfigurationError(
            "Invalid remote filesystem path"
        )

    return value


def validate_operator_configuration(config):
    """Validate SSH and remote controller settings."""

    if not isinstance(config, dict):
        raise UtilityConfigurationError(
            "Invalid operator configuration"
        )

    if (
        type(config.get("schema_version")) is not int
        or config["schema_version"] != 1
    ):
        raise UtilityConfigurationError(
            "Unsupported configuration schema version"
        )

    ssh = _require_object(config, "ssh")
    remote = _require_object(config, "remote")

    module = remote.get("controller_module")

    if module != "utilities.raspberrypi.maintenance":
        raise UtilityConfigurationError(
            "Invalid maintenance controller module"
        )

    return {
        "schema_version": 1,
        "ssh": {
            "destination": _validate_destination(
                ssh.get("destination")
            ),
            "connect_timeout_seconds": _require_integer(
                ssh, "connect_timeout_seconds", 1, 120
            ),
            "server_alive_interval_seconds": _require_integer(
                ssh, "server_alive_interval_seconds", 1, 300
            ),
            "server_alive_count_max": _require_integer(
                ssh, "server_alive_count_max", 1, 10
            ),
        },
        "remote": {
            "application_directory": _validate_remote_path(
                remote.get("application_directory"),
                application_directory=True
            ),
            "python": _validate_remote_path(
                remote.get("python")
            ),
            "controller_module": module,
        },
    }


def load_operator_configuration(
    config_path=DEFAULT_CONFIG_PATH,
    *,
    private=True
):
    """Load and validate macOS operator configuration."""

    config = load_configuration(
        config_path, private=private
    )

    return validate_operator_configuration(config)
