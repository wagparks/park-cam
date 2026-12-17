"""Observe Linux application locks without acquiring them.

Lock observations are point-in-time diagnostics.

Neither the absence of a lock file nor the absence of a
matching kernel lock establishes deployment safety.
"""

import os
import re
import stat

from pathlib import Path


DEFAULT_LOCK_FILE = "runtime/park-cam.lock"

PROC_LOCKS_PATH = Path("/proc/locks")

MAX_PROC_LOCKS_BYTES = 4 * 1024 * 1024


def build_lock_status(
    status="unknown",
    *,
    enabled=None,
    path=None,
):
    """Build a sanitized lock observation."""

    return {
        "enabled": enabled,
        "path": str(path) if path is not None else None,
        "status": status,
    }


def parse_kernel_locks(content, device, inode):
    """Identify an active exclusive FLOCK for a file.

    Ignore blocked lock requests.

    Return unknown for malformed kernel records rather
    than claiming that no matching lock was observed.
    """

    expected_major = os.major(device)
    expected_minor = os.minor(device)

    malformed = False

    for line in content.splitlines():

        fields = line.split()

        if not fields:
            continue

        if len(fields) > 1 and fields[1] == "->":
            continue

        if len(fields) < 8:
            malformed = True
            continue

        if re.fullmatch(r"[0-9]+:", fields[0]) is None:
            malformed = True
            continue

        lock_type = fields[1]
        lock_mode = fields[3]

        identity = re.fullmatch(
            r"([0-9a-fA-F]+):([0-9a-fA-F]+):([0-9]+)",
            fields[5],
        )

        if identity is None:
            malformed = True
            continue

        try:
            major = int(identity.group(1), 16)
            minor = int(identity.group(2), 16)
            file_inode = int(identity.group(3), 10)

        except ValueError:
            malformed = True
            continue

        if (
            major != expected_major
            or minor != expected_minor
            or file_inode != inode
        ):
            continue

        if (
            lock_type == "FLOCK"
            and lock_mode == "WRITE"
        ):
            return "held"

        # A different lock type or mode on the same
        # file is not evidence of an exclusive FLOCK.
        malformed = True

    if malformed:
        return "unknown"

    return "not_observed"


def observe_kernel_lock(
    path,
    *,
    proc_locks_path=PROC_LOCKS_PATH,
):
    """Observe a file's lock without opening the lock file."""

    try:
        before = path.lstat()

    except FileNotFoundError:
        return "missing"

    except OSError:
        return "unknown"

    if not stat.S_ISREG(before.st_mode):
        return "invalid"

    try:
        with proc_locks_path.open("rb") as stream:

            content = stream.read(
                MAX_PROC_LOCKS_BYTES + 1
            )

        if len(content) > MAX_PROC_LOCKS_BYTES:
            return "unknown"

        observation = parse_kernel_locks(
            content.decode("ascii"),
            before.st_dev,
            before.st_ino,
        )

        after = path.lstat()

        if not stat.S_ISREG(after.st_mode):
            return "unknown"

        if (
            before.st_dev != after.st_dev
            or before.st_ino != after.st_ino
        ):
            return "unknown"

        return observation

    except (OSError, UnicodeError, ValueError):
        return "unknown"


def inspect_application_lock(
    directory,
    config,
    *,
    proc_locks_path=PROC_LOCKS_PATH,
):
    """Inspect explicitly configured application locking.

    Do not assume that an application implements locking
    merely because the redesigned application has defaults.
    """

    if not isinstance(config, dict):
        return build_lock_status()

    if "locking" not in config:
        return build_lock_status()

    locking = config["locking"]

    if not isinstance(locking, dict):
        return build_lock_status("invalid")

    enabled = locking.get("enabled")

    if "enabled" not in locking:
        return build_lock_status()

    if type(enabled) is not bool:
        return build_lock_status("invalid")

    if not enabled:
        return build_lock_status(
            "disabled",
            enabled=False,
        )

    value = locking.get(
        "lock_file",
        DEFAULT_LOCK_FILE,
    )

    if (
        not isinstance(value, str)
        or not value.strip()
        or "\x00" in value
    ):
        return build_lock_status(
            "invalid",
            enabled=True,
        )

    try:
        path = Path(value)

        if not path.is_absolute():
            path = directory / path

        # Match application runtime path normalization,
        # while refusing a final-component symlink.
        if path.is_symlink():
            return build_lock_status(
                "invalid",
                enabled=True,
            )

        path = path.resolve()

        observation = observe_kernel_lock(
            path,
            proc_locks_path=proc_locks_path,
        )

        return build_lock_status(
            observation,
            enabled=True,
            path=path,
        )

    except (OSError, RuntimeError, ValueError):
        return build_lock_status(
            enabled=True,
        )
