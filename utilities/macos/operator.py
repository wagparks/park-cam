"""Provide the macOS read-only maintenance operator.

Coordinate private configuration loading, bounded SSH
transport and remote controller response validation.

No state-changing maintenance commands are supported.
"""

import argparse
import json
import os
import sys

from datetime import datetime, timezone

from utilities.configuration import (
    UtilityConfigurationError,
)

from utilities.macos.operator_config import (
    DEFAULT_CONFIG_PATH,
    load_operator_configuration,
)

from utilities.macos.ssh_transport import (
    SUPPORTED_COMMANDS,
    SSHTransportError,
    execute_ssh,
)

from utilities.macos.controller_response import (
    ControllerResponseError,
    validate_controller_response,
)


OPERATOR_VERSION = "0.1.0"
OPERATOR_ERROR_SCHEMA_VERSION = 1

EXIT_LOCAL_CONFIGURATION = 10
EXIT_SSH_TRANSPORT = 11
EXIT_CONTROLLER_PROTOCOL = 12
EXIT_LOCAL_OPERATIONAL = 13
EXIT_OUTPUT_STREAM = 14
EXIT_INTERRUPTED = 130


class OperatorOutputError(RuntimeError):
    """Represent an unavailable operator output stream."""


class OperatorArgumentError(RuntimeError):
    """Represent invalid local command-line arguments."""


class OperatorArgumentParser(argparse.ArgumentParser):
    """Avoid exposing arbitrary argument contents in errors."""

    def error(self, message):
        raise OperatorArgumentError(
            "Invalid operator arguments"
        )


def _utc_timestamp():
    """Return a UTC timestamp with second precision."""

    return datetime.now(
        timezone.utc
    ).strftime("%Y-%m-%dT%H:%M:%SZ")


def _build_parser():
    """Construct the read-only operator command parser."""

    parser = OperatorArgumentParser(
        prog="park-cam-operator",
        description=(
            "Read-only Raspberry Pi maintenance operator"
        ),
        allow_abbrev=False,
    )

    parser.add_argument(
        "--config",
        default=DEFAULT_CONFIG_PATH,
        help=(
            "Path to private operator configuration"
        ),
    )

    parser.add_argument(
        "command",
        choices=SUPPORTED_COMMANDS,
        help="Remote maintenance controller command",
    )

    return parser


def _silence_failed_stream(stream):
    """Prevent interpreter shutdown from flushing a failed stream.

    Only redirect actual standard output or standard error.
    In-memory streams and other caller-owned streams are
    left unchanged.
    """

    if stream is not sys.__stdout__ and stream is not sys.__stderr__:
        return

    descriptor = None

    try:
        target = stream.fileno()

        descriptor = os.open(
            os.devnull, os.O_WRONLY
        )

        os.dup2(descriptor, target)

    except (OSError, ValueError, AttributeError):
        pass

    finally:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass


def _write_json(stream, response):
    """Write exactly one ASCII-safe JSON response line."""

    output = json.dumps(
        response,
        ensure_ascii=True,
        allow_nan=False,
        separators=(",", ":"),
    )

    try:
        stream.write(output + "\n")
        stream.flush()

    except (OSError, ValueError):
        _silence_failed_stream(stream)

        raise OperatorOutputError(
            "Unable to deliver operator output"
        ) from None


def _write_local_error(
    command,
    code,
    message,
):
    """Write a sanitized local operator error to stderr."""

    response = {
        "operator_schema_version":
            OPERATOR_ERROR_SCHEMA_VERSION,
        "operator_version": OPERATOR_VERSION,
        "source": "macos_operator",
        "command": command,
        "success": False,
        "timestamp": _utc_timestamp(),
        "error": {
            "code": code,
            "message": message,
        },
    }

    try:
        _write_json(sys.stderr, response)

    except OperatorOutputError:
        # Error reporting is best effort. Preserve the
        # original failure when stderr is unavailable.
        pass


def main(argv=None):
    """Execute one read-only maintenance command."""

    command = None

    try:
        parser = _build_parser()
        arguments = parser.parse_args(argv)

        command = arguments.command

        config = load_operator_configuration(
            arguments.config,
            private=True,
        )

        result = execute_ssh(
            config, command
        )

        response = validate_controller_response(
            result, command
        )

        _write_json(sys.stdout, response)

        return result.returncode

    except OperatorOutputError:
        _write_local_error(
            command,
            "OUTPUT_STREAM_ERROR",
            "Unable to deliver operator output",
        )

        return EXIT_OUTPUT_STREAM

    except OperatorArgumentError:
        _write_local_error(
            command,
            "INVALID_ARGUMENTS",
            "Invalid operator arguments; use --help",
        )

        return 2

    except UtilityConfigurationError:
        _write_local_error(
            command,
            "LOCAL_CONFIGURATION_ERROR",
            "Unable to load valid private operator configuration",
        )

        return EXIT_LOCAL_CONFIGURATION

    except SSHTransportError as error:
        _write_local_error(
            command,
            error.code,
            error.public_message,
        )

        return EXIT_SSH_TRANSPORT

    except ControllerResponseError:
        _write_local_error(
            command,
            "CONTROLLER_PROTOCOL_ERROR",
            "Invalid or incompatible controller response",
        )

        return EXIT_CONTROLLER_PROTOCOL

    except KeyboardInterrupt:
        _write_local_error(
            command,
            "OPERATOR_INTERRUPTED",
            "Operator interrupted by user",
        )

        return EXIT_INTERRUPTED

    except Exception:
        _write_local_error(
            command,
            "LOCAL_OPERATIONAL_ERROR",
            "Unexpected local operator failure",
        )

        return EXIT_LOCAL_OPERATIONAL


if __name__ == "__main__":
    raise SystemExit(main())
