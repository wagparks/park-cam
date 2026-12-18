"""Validate responses from the remote maintenance controller.

Validate the response envelope independently of SSH transport
and command-specific health or application status information.

This module performs no network or filesystem operations.
"""

import json
import math
import re

from datetime import datetime

from utilities.macos.ssh_transport import (
    MAX_STDOUT_BYTES,
    SUPPORTED_COMMANDS,
    SSHResult,
)


RESPONSE_SCHEMA_VERSION = 1

RESPONSE_FIELDS = frozenset({
    "schema_version",
    "command",
    "success",
    "timestamp",
    "data",
    "error",
})

ERROR_FIELDS = frozenset({
    "code",
    "message",
})

CONTROLLER_ERROR_CODES = {
    1: frozenset({"OPERATIONAL_ERROR"}),
    2: frozenset({
        "INVALID_ARGUMENTS",
        "UNSUPPORTED_COMMAND",
    }),
    3: frozenset({"CONFIGURATION_ERROR"}),
    4: frozenset({"UNSUPPORTED_PLATFORM"}),
    5: frozenset({"SAFETY_RESTRICTION"}),
}


class ControllerResponseError(RuntimeError):
    """Represent an invalid controller response."""


def _reject_duplicate_keys(pairs):
    """Reject ambiguous JSON objects."""

    result = {}

    for key, value in pairs:
        if key in result:
            raise ControllerResponseError(
                "Duplicate controller response key"
            )

        result[key] = value

    return result


def _reject_constant(value):
    """Reject nonstandard JSON numeric constants."""

    raise ControllerResponseError(
        "Invalid controller response number"
    )


def _parse_float(value):
    """Reject numeric values outside finite float range."""

    number = float(value)

    if not math.isfinite(number):
        raise ControllerResponseError(
            "Invalid controller response number"
        )

    return number


def _validate_timestamp(value):
    """Require a valid UTC timestamp with second precision."""

    if (
        not isinstance(value, str)
        or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
            r"T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
            value,
        )
    ):
        raise ControllerResponseError(
            "Invalid controller response timestamp"
        )

    try:
        datetime.strptime(
            value, "%Y-%m-%dT%H:%M:%SZ"
        )
    except ValueError:
        raise ControllerResponseError(
            "Invalid controller response timestamp"
        ) from None


def _decode_response(stdout):
    """Decode exactly one bounded JSON response line."""

    if not isinstance(stdout, bytes):
        raise ControllerResponseError(
            "Invalid controller response output"
        )

    if not stdout:
        raise ControllerResponseError(
            "Empty controller response"
        )

    if len(stdout) > MAX_STDOUT_BYTES:
        raise ControllerResponseError(
            "Controller response size limit exceeded"
        )

    if (
        not stdout.endswith(b"\n")
        or stdout.count(b"\n") != 1
        or b"\r" in stdout
    ):
        raise ControllerResponseError(
            "Expected one controller JSON response line"
        )

    try:
        text = stdout.decode(
            "utf-8", errors="strict"
        )

        response = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_constant,
            parse_float=_parse_float,
        )

    except ControllerResponseError:
        raise

    except (
        UnicodeError,
        ValueError,
        OverflowError,
        RecursionError,
    ):
        raise ControllerResponseError(
            "Invalid controller response JSON"
        ) from None

    return response


def _validate_envelope(response, command):
    """Validate common response envelope fields."""

    if not isinstance(response, dict):
        raise ControllerResponseError(
            "Controller response must be an object"
        )

    if set(response) != RESPONSE_FIELDS:
        raise ControllerResponseError(
            "Invalid controller response fields"
        )

    if (
        type(response["schema_version"]) is not int
        or response["schema_version"]
        != RESPONSE_SCHEMA_VERSION
    ):
        raise ControllerResponseError(
            "Unsupported controller response schema"
        )

    if response["command"] != command:
        raise ControllerResponseError(
            "Controller response command mismatch"
        )

    if type(response["success"]) is not bool:
        raise ControllerResponseError(
            "Invalid controller response success flag"
        )

    _validate_timestamp(response["timestamp"])


def _validate_success(response, returncode):
    """Validate a successful controller response."""

    if returncode != 0:
        raise ControllerResponseError(
            "Controller success and exit code mismatch"
        )

    if response["error"] is not None:
        raise ControllerResponseError(
            "Successful controller response contains error"
        )

    if not isinstance(response["data"], dict):
        raise ControllerResponseError(
            "Invalid successful controller response data"
        )


def _validate_failure(response, returncode):
    """Validate a structured controller failure."""

    if returncode not in CONTROLLER_ERROR_CODES:
        raise ControllerResponseError(
            "Invalid controller failure exit code"
        )

    if response["data"] is not None:
        raise ControllerResponseError(
            "Failed controller response contains data"
        )

    error = response["error"]

    if (
        not isinstance(error, dict)
        or set(error) != ERROR_FIELDS
    ):
        raise ControllerResponseError(
            "Invalid controller error object"
        )

    code = error["code"]
    message = error["message"]

    if (
        not isinstance(code, str)
        or code not in CONTROLLER_ERROR_CODES[returncode]
    ):
        raise ControllerResponseError(
            "Controller error and exit code mismatch"
        )

    if (
        not isinstance(message, str)
        or not message.strip()
        or len(message) > 1024
        or not message.isprintable()
    ):
        raise ControllerResponseError(
            "Invalid controller error message"
        )


def validate_controller_response(result, command):
    """Validate a completed SSH controller response.

    Valid controller failures are returned to the caller.
    Malformed or incompatible responses raise a sanitized
    ControllerResponseError.

    Successful execution does not imply system health.
    """

    if (
        not isinstance(command, str)
        or command not in SUPPORTED_COMMANDS
    ):
        raise ControllerResponseError(
            "Unsupported requested controller command"
        )

    if not isinstance(result, SSHResult):
        raise ControllerResponseError(
            "Invalid SSH transport result"
        )

    if type(result.returncode) is not int:
        raise ControllerResponseError(
            "Invalid controller exit code"
        )

    if (
        not isinstance(result.stderr, bytes)
        or result.stderr
    ):
        raise ControllerResponseError(
            "Unexpected controller standard error output"
        )

    response = _decode_response(result.stdout)

    _validate_envelope(response, command)

    if response["success"]:
        _validate_success(
            response, result.returncode
        )
    else:
        _validate_failure(
            response, result.returncode
        )

    return response
