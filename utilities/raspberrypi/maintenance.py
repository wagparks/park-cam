"""Provide the Raspberry Pi maintenance controller.

Expose explicitly supported maintenance operations through a
versioned JSON command-line interface.

The controller foundation does not modify application files,
scheduler entries, or persistent maintenance state.
"""

import argparse
import json
import platform
import sys

from datetime import datetime, timezone

from utilities.configuration import (
    UtilityConfigurationError,
)

from utilities.raspberrypi.application_status import (
    collect_application_status,
)

from utilities.raspberrypi.system_health import (
    UnsupportedPlatformError,
    collect_system_health,
)


RESPONSE_SCHEMA_VERSION = 1
CONTROLLER_VERSION = "0.2.0"

EXIT_SUCCESS = 0
EXIT_OPERATIONAL_ERROR = 1
EXIT_INVALID_ARGUMENTS = 2
EXIT_CONFIGURATION_ERROR = 3
EXIT_UNSUPPORTED_PLATFORM = 4
EXIT_SAFETY_RESTRICTION = 5


class ControllerArgumentError(ValueError):
    """Represent invalid controller command-line arguments."""


class ControllerArgumentParser(argparse.ArgumentParser):
    """Allow argument errors to use the JSON response contract."""

    def error(self, message):
        raise ControllerArgumentError(message)


def utc_timestamp():
    """Return the current UTC time in ISO 8601 format."""

    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def build_response(command, *, data=None, error=None):
    """Build a versioned controller response."""

    return {
        "schema_version": RESPONSE_SCHEMA_VERSION,
        "command": command,
        "success": error is None,
        "timestamp": utc_timestamp(),
        "data": data if error is None else None,
        "error": error,
    }


def write_response(response, *, stream=None):
    """Write one JSON response followed by a newline."""

    if stream is None:
        stream = sys.stdout

    stream.write(
        json.dumps(
            response,
            ensure_ascii=True,
            allow_nan=False,
        )
        + "\n"
    )
    stream.flush()


def version_command():
    """Return controller and runtime version information."""

    return {
        "controller_version": CONTROLLER_VERSION,
        "response_schema_version": RESPONSE_SCHEMA_VERSION,
        "python_version": platform.python_version(),
        "platform": platform.system(),
        "architecture": platform.machine(),
        "supported_commands": ["version", "health", "status"],
    }


def build_parser():
    """Create the controller command-line argument parser."""

    parser = ControllerArgumentParser(
        prog="park-cam-maintenance",
        description="Whitefish Dog Park maintenance controller",
        allow_abbrev=False,
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
        parser_class=ControllerArgumentParser,
    )

    subparsers.add_parser(
        "version",
        help="Report controller and runtime versions",
        allow_abbrev=False,
    )

    subparsers.add_parser(
        "health",
        help="Report read-only Linux system health",
        allow_abbrev=False,
    )

    subparsers.add_parser(
        "status",
        help="Report read-only application status",
        allow_abbrev=False,
    )

    return parser


def main(argv=None):
    """Execute a supported controller command."""

    parser = build_parser()

    try:
        arguments = parser.parse_args(argv)
    except ControllerArgumentError:
        write_response(
            build_response(
                None,
                error={
                    "code": "INVALID_ARGUMENTS",
                    "message": "Invalid controller command or arguments",
                },
            )
        )
        return EXIT_INVALID_ARGUMENTS

    command = arguments.command

    try:
        if command == "version":
            data = version_command()
        elif command == "health":
            data = collect_system_health()
        elif command == "status":
            data = collect_application_status()
        else:
            write_response(
                build_response(
                    command,
                    error={
                        "code": "UNSUPPORTED_COMMAND",
                        "message": "Unsupported controller command",
                    },
                )
            )
            return EXIT_INVALID_ARGUMENTS

    except UtilityConfigurationError:
        write_response(
            build_response(
                command,
                error={
                    "code": "CONFIGURATION_ERROR",
                    "message": (
                        "Unable to load valid maintenance "
                        "configuration"
                    ),
                },
            )
        )
        return EXIT_CONFIGURATION_ERROR

    except UnsupportedPlatformError:
        write_response(
            build_response(
                command,
                error={
                    "code": "UNSUPPORTED_PLATFORM",
                    "message": (
                        "Linux is required for system "
                        "health reporting"
                        if command == "health"
                        else "Linux is required for "
                        "application status"
                    ),
                },
            )
        )
        return EXIT_UNSUPPORTED_PLATFORM

    except Exception:
        write_response(
            build_response(
                command,
                error={
                    "code": "OPERATIONAL_ERROR",
                    "message": "Controller operation failed",
                },
            )
        )
        return EXIT_OPERATIONAL_ERROR

    write_response(
        build_response(command, data=data)
    )

    return EXIT_SUCCESS


if __name__ == "__main__":
    sys.exit(main())
