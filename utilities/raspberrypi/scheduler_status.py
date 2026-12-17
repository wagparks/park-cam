"""Inspect application scheduler configuration without modifying it.

Only the current user's crontab is inspected.

A configured entry does not establish that the cron daemon
is running or that scheduled application executions succeed.
"""

import os
import re
import shlex
import shutil
import stat
import subprocess

from pathlib import Path


CRONTAB_TIMEOUT_SECONDS = 5

MAX_CRONTAB_BYTES = 1024 * 1024

SUPPORTED_CRON_MACROS = {
    "@reboot",
    "@yearly",
    "@annually",
    "@monthly",
    "@weekly",
    "@daily",
    "@midnight",
    "@hourly",
}

CRON_FIELD_PATTERN = re.compile(
    r"[0-9A-Za-z*,/-]+"
)

ENVIRONMENT_ASSIGNMENT = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*\s*="
)

SUPPORTED_SHELLS = {
    "/bin/sh",
    "/bin/bash",
    "/usr/bin/sh",
    "/usr/bin/bash",
}


def inspect_scheduler_script(path):
    """Observe scheduler script availability."""

    try:
        metadata = path.stat()

        if not stat.S_ISREG(metadata.st_mode):
            return "invalid"

        if not os.access(path, os.R_OK | os.X_OK):
            return "inaccessible"

        return "available"

    except FileNotFoundError:
        return "missing"

    except PermissionError:
        return "inaccessible"

    except OSError:
        return "unknown"


def read_current_crontab():
    """Read the current user's crontab without changing it.

    Return None when the crontab cannot be reliably obtained.

    Raw output is retained internally and must not be
    included in controller responses.
    """

    executable = shutil.which("crontab")

    if executable is None:
        return None

    environment = dict(os.environ)
    environment["LC_ALL"] = "C"

    try:
        result = subprocess.run(
            [executable, "-l"],
            capture_output=True,
            timeout=CRONTAB_TIMEOUT_SECONDS,
            env=environment,
            check=False,
        )

        if (
            len(result.stdout) > MAX_CRONTAB_BYTES
            or len(result.stderr) > MAX_CRONTAB_BYTES
        ):
            return None

        if result.returncode == 0:
            return result.stdout.decode("utf-8")

        if (
            result.returncode == 1
            and not result.stdout
            and re.fullmatch(
                rb"no crontab for [^\r\n]+\r?\n?",
                result.stderr,
            )
        ):
            return ""

        return None

    except (
        OSError,
        UnicodeError,
        subprocess.SubprocessError,
    ):
        return None


def extract_cron_command(line):
    """Extract the command from a recognized cron entry."""

    line = line.strip()

    if not line or line.startswith("#"):
        return "ignored", None

    if ENVIRONMENT_ASSIGNMENT.match(line):
        return "ignored", None

    if line.startswith("@"):
        fields = line.split(None, 1)

        if (
            len(fields) != 2
            or fields[0] not in SUPPORTED_CRON_MACROS
        ):
            return "unknown", None

        return "command", fields[1]

    fields = line.split(None, 5)

    if len(fields) != 6:
        return "unknown", None

    if not all(
        CRON_FIELD_PATTERN.fullmatch(field)
        for field in fields[:5]
    ):
        return "unknown", None

    return "command", fields[5]


def match_scheduler_command(command, script):
    """Recognize narrowly supported scheduler invocations.

    Complex shell commands are not executed or interpreted.
    """

    # Cron percent processing and shell expansion are
    # outside the supported inspection grammar.
    if any(
        character in command
        for character in (
            "%",
            "$",
            "`",
            ";",
            "|",
            "&",
            "<",
            ">",
            "\\",
            "\x00",
        )
    ):
        return "unknown"

    try:
        arguments = shlex.split(
            command,
            comments=False,
            posix=True,
        )

    except ValueError:
        return "unknown"

    if not arguments:
        return "unknown"

    if arguments[0] in SUPPORTED_SHELLS:

        if len(arguments) < 2:
            return "unknown"

        candidate = arguments[1]

        if candidate.startswith("-"):
            return "unknown"

    else:
        candidate = arguments[0]

    try:
        path = Path(candidate)

        if not path.is_absolute():
            return "unknown"

        if path == script:
            return "match"

        return "other"

    except (OSError, ValueError):
        return "unknown"


def inspect_schedule(script, crontab):
    """Report recognized references in a crontab snapshot."""

    if crontab is None:
        return "unknown", None

    matching = 0
    ambiguous = False

    for line in crontab.splitlines():

        kind, command = extract_cron_command(line)

        if kind == "ignored":
            continue

        if kind == "unknown":
            ambiguous = True
            continue

        observation = match_scheduler_command(
            command,
            script,
        )

        if observation == "match":
            matching += 1

        elif observation == "unknown":
            ambiguous = True

    if matching:
        return "configured", matching

    if ambiguous:
        return "unknown", None

    return "not_observed", 0


def inspect_scheduler(script, crontab):
    """Build a sanitized scheduler status record."""

    schedule_status, matching_entries = inspect_schedule(
        script,
        crontab,
    )

    return {
        "script_status": inspect_scheduler_script(script),
        "schedule_status": schedule_status,
        "matching_entries": matching_entries,
    }
