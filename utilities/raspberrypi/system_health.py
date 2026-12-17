"""Collect read-only Linux system health information.

Use standard-library interfaces and Linux virtual filesystems.

Health collection does not execute external commands, modify
system settings, or require elevated privileges.
"""

import math
import os
import platform
import shutil
import socket

from pathlib import Path


class UnsupportedPlatformError(RuntimeError):
    """Represent an unsupported system health platform."""


def read_uptime(path=Path("/proc/uptime")):
    """Return system uptime in whole seconds."""

    try:
        fields = path.read_text(encoding="ascii").split()
        seconds = float(fields[0])

        if not math.isfinite(seconds) or seconds < 0:
            return None

        return int(seconds)

    except (OSError, UnicodeError, ValueError, IndexError):
        return None


def read_memory(path=Path("/proc/meminfo")):
    """Return Linux memory capacity and utilization."""

    try:
        values = {}

        for line in path.read_text(
            encoding="ascii"
        ).splitlines():

            key, separator, value = line.partition(":")

            if not separator:
                continue

            if key not in ("MemTotal", "MemAvailable"):
                continue

            fields = value.split()

            if len(fields) != 2 or fields[1] != "kB":
                return None

            if key in values:
                return None

            values[key] = int(fields[0]) * 1024

        total = values["MemTotal"]
        available = values["MemAvailable"]

        if total <= 0 or not 0 <= available <= total:
            return None

        used = total - available

        return {
            "total_bytes": total,
            "available_bytes": available,
            "used_bytes": used,
            "used_percent": round(used / total * 100, 2),
        }

    except (OSError, UnicodeError, ValueError, KeyError):
        return None


def read_temperature(
    path=Path("/sys/class/thermal/thermal_zone0/temp")
):
    """Return thermal zone temperature in degrees Celsius."""

    try:
        millidegrees = int(
            path.read_text(encoding="ascii").strip()
        )

        temperature = millidegrees / 1000

        if not -50 <= temperature <= 150:
            return None

        return round(temperature, 2)

    except (OSError, UnicodeError, ValueError, OverflowError):
        return None


def read_load_average():
    """Return one-, five-, and fifteen-minute load averages."""

    try:
        values = os.getloadavg()

        if len(values) != 3 or any(
            not math.isfinite(value) or value < 0
            for value in values
        ):
            return None

        return {
            "one_minute": values[0],
            "five_minutes": values[1],
            "fifteen_minutes": values[2],
        }

    except (OSError, AttributeError):
        return None


def read_disk_usage(path=Path("/")):
    """Return filesystem capacity and utilization."""

    try:
        usage = shutil.disk_usage(path)

        if (
            usage.total <= 0
            or usage.used < 0
            or usage.free < 0
            or usage.used + usage.free > usage.total
        ):
            return None

        return {
            "total_bytes": usage.total,
            "used_bytes": usage.used,
            "free_bytes": usage.free,
            "used_percent": round(
                usage.used / usage.total * 100, 2
            ),
        }

    except OSError:
        return None


def collect_system_health():
    """Collect system health information on Linux."""

    if platform.system() != "Linux":
        raise UnsupportedPlatformError(
            "Linux is required for system health reporting"
        )

    metrics = {
        "uptime_seconds": read_uptime(),
        "load_average": read_load_average(),
        "memory": read_memory(),
        "root_filesystem": read_disk_usage(),
        "thermal_zone0_celsius": read_temperature(),
    }

    unavailable = [
        name
        for name, value in metrics.items()
        if value is None
    ]

    return {
        "hostname": socket.gethostname(),
        "platform": platform.system(),
        "kernel_version": platform.release(),
        "architecture": platform.machine(),
        "metrics": metrics,
        "unavailable_metrics": unavailable,
        "collection_complete": not unavailable,
    }
