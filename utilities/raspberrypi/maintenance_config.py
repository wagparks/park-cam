"""Load and validate Raspberry Pi maintenance configuration.

Resolve installation paths without assuming a particular
developer, service account, or current working directory.

Configuration validation does not modify application files,
scheduler entries, or maintenance state.
"""

from pathlib import Path

from utilities.configuration import (
    UtilityConfigurationError,
    load_configuration,
    resolve_path,
)


APPLICATION_DIRECTORY = Path(__file__).resolve().parents[2]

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
            f"Invalid maintenance setting: {key}"
        )

    return value


def validate_maintenance_configuration(
    config, *, base_directory=APPLICATION_DIRECTORY
):
    """Validate maintenance settings and normalize paths."""

    if not isinstance(config, dict):
        raise UtilityConfigurationError(
            "Invalid maintenance configuration"
        )

    if (
        type(config.get("schema_version")) is not int
        or config["schema_version"] != 1
    ):
        raise UtilityConfigurationError(
            "Unsupported configuration schema version"
        )

    base = resolve_path(".", base_directory)

    maintenance = _require_object(config, "maintenance")
    applications = _require_object(config, "applications")

    settings = {
        "state_directory": resolve_path(
            maintenance.get("state_directory"), base
        ),
        "default_duration_minutes": _require_integer(
            maintenance, "default_duration_minutes", 1, 1440
        ),
        "maximum_duration_minutes": _require_integer(
            maintenance, "maximum_duration_minutes", 1, 1440
        ),
        "drain_timeout_seconds": _require_integer(
            maintenance, "drain_timeout_seconds", 1, 900
        ),
        "validation_timeout_seconds": _require_integer(
            maintenance, "validation_timeout_seconds", 60, 3600
        ),
        "overdue_check_interval_minutes": _require_integer(
            maintenance, "overdue_check_interval_minutes", 1, 60
        ),
    }

    if (
        settings["default_duration_minutes"]
        > settings["maximum_duration_minutes"]
    ):
        raise UtilityConfigurationError(
            "Default duration exceeds maximum duration"
        )

    normalized = {}

    for environment in ("production", "development"):

        application = _require_object(
            applications, environment
        )

        directory = resolve_path(
            application.get("directory"), base
        )

        configuration = resolve_path(
            application.get("configuration"), directory
        )

        scheduler_command = resolve_path(
            application.get("scheduler_command"), directory
        )

        normalized[environment] = {
            "directory": directory,
            "configuration": configuration,
            "scheduler_command": scheduler_command,
        }

    production = normalized["production"]
    development = normalized["development"]

    prod_dir = production["directory"]
    dev_dir = development["directory"]

    if (
        prod_dir == dev_dir
        or prod_dir in dev_dir.parents
        or dev_dir in prod_dir.parents
    ):
        raise UtilityConfigurationError(
            "Application directory collision"
        )

    # Prevent cross-environment configuration and scheduler
    # references, including collisions across different roles.

    application_paths = {}

    for environment, application in normalized.items():

        other_environment = (
            "development"
            if environment == "production"
            else "production"
        )

        other_directory = normalized[
            other_environment
        ]["directory"]

        for key in ("configuration", "scheduler_command"):

            target = application[key]

            if (
                target == other_directory
                or other_directory in target.parents
            ):
                raise UtilityConfigurationError(
                    "Cross-environment application path"
                )

            if target in application_paths:
                raise UtilityConfigurationError(
                    "Application file path collision"
                )

            application_paths[target] = (environment, key)

            for directory in (prod_dir, dev_dir):
                if (
                    target == directory
                    or target in directory.parents
                ):
                    raise UtilityConfigurationError(
                        "Application file and directory collision"
                    )

    paths = tuple(application_paths)

    for index, first in enumerate(paths):
        for second in paths[index + 1:]:
            if (
                first in second.parents
                or second in first.parents
            ):
                raise UtilityConfigurationError(
                    "Nested application file path collision"
                )

    # Maintenance recovery information must remain independent
    # of either application checkout and the controller source.

    state_directory = settings["state_directory"]

    protected_paths = {
        base,
        prod_dir,
        dev_dir,
        *application_paths,
    }

    for protected_path in protected_paths:
        if (
            state_directory == protected_path
            or state_directory in protected_path.parents
            or protected_path in state_directory.parents
        ):
            raise UtilityConfigurationError(
                "Maintenance state directory collision"
            )

    return {
        "schema_version": 1,
        "maintenance": settings,
        "applications": normalized,
    }


def load_maintenance_configuration(
    config_path=DEFAULT_CONFIG_PATH,
    *,
    private=True,
    base_directory=APPLICATION_DIRECTORY
):
    """Load and validate maintenance configuration."""

    config = load_configuration(
        config_path, private=private
    )

    return validate_maintenance_configuration(
        config, base_directory=base_directory
    )
