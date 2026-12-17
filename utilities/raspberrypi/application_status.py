"""Collect read-only application and maintenance status.

Keep production and development observations independent.

Status collection does not execute either application,
acquire application locks, modify scheduler entries,
or contact external services.
"""

import json
import os
import platform
import re
import shutil
import stat
import subprocess

from pathlib import Path

from utilities.raspberrypi.scheduler_status import (
    inspect_scheduler,
    read_current_crontab,
)

from utilities.raspberrypi.lock_status import (
    build_lock_status,
    inspect_application_lock,
)

from utilities.raspberrypi.maintenance_config import (
    DEFAULT_CONFIG_PATH,
    load_maintenance_configuration,
)

from utilities.raspberrypi.system_health import (
    UnsupportedPlatformError,
)


APPLICATION_ENVIRONMENTS = (
    "production",
    "development",
)


MAX_APPLICATION_CONFIG_BYTES = 1024 * 1024


def inspect_directory(path):
    """Inspect an application directory without modifying it."""

    result = {
        "path": str(path),
        "status": "unknown",
    }

    try:
        metadata = path.stat()

        if not stat.S_ISDIR(metadata.st_mode):
            result["status"] = "invalid"

        elif not os.access(path, os.R_OK | os.X_OK):
            result["status"] = "inaccessible"

        else:
            result["status"] = "available"

    except FileNotFoundError:
        result["status"] = "missing"

    except PermissionError:
        result["status"] = "inaccessible"

    except OSError:
        pass

    return result


def reject_duplicate_keys(pairs):
    """Reject ambiguous JSON configuration objects."""

    result = {}

    for key, value in pairs:

        if key in result:
            raise ValueError("Duplicate configuration key")

        result[key] = value

    return result


def reject_json_constant(value):
    """Reject nonstandard JSON numeric constants."""

    raise ValueError("Invalid JSON numeric constant")


def read_application_configuration(path):
    """Read bounded application JSON without exposing contents."""

    descriptor = None

    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
        )

        metadata = os.fstat(descriptor)

        if not stat.S_ISREG(metadata.st_mode):
            return "invalid", None

        if metadata.st_size > MAX_APPLICATION_CONFIG_BYTES:
            return "invalid", None

        stream = os.fdopen(descriptor, "rb")
        descriptor = None

        with stream:
            content = stream.read(
                MAX_APPLICATION_CONFIG_BYTES + 1
            )

        if len(content) > MAX_APPLICATION_CONFIG_BYTES:
            return "invalid", None

        config = json.loads(
            content.decode("utf-8"),
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=reject_json_constant,
        )

        if not isinstance(config, dict):
            return "invalid", None

        return "available", config

    except FileNotFoundError:
        return "missing", None

    except PermissionError:
        return "inaccessible", None

    except (ValueError, UnicodeError, RecursionError):
        return "invalid", None

    except OSError:
        return "unknown", None

    finally:
        if descriptor is not None:
            os.close(descriptor)


def inspect_configuration(path, expected_environment):
    """Inspect JSON validity and declared environment identity."""

    status, config = read_application_configuration(path)

    return describe_configuration(
        status,
        config,
        expected_environment,
    )


def describe_configuration(
    status,
    config,
    expected_environment,
):
    """Describe a previously collected configuration snapshot."""

    result = {
        "status": status,
        "environment": None,
        "environment_matches": None,
        "validation_scope": "none",
    }

    if config is None:
        return result

    result["validation_scope"] = "basic"

    environment = config.get("environment")

    if environment not in APPLICATION_ENVIRONMENTS:
        result["status"] = "invalid"
        result["environment_matches"] = False
        return result

    result["environment"] = environment

    result["environment_matches"] = (
        environment == expected_environment
    )

    if not result["environment_matches"]:
        result["status"] = "invalid"

    return result


def inspect_python(directory):
    """Inspect the expected virtual environment interpreter.

    Interpreter availability does not establish Python version,
    dependency availability, or successful execution.
    """

    path = directory / ".venv" / "bin" / "python"

    result = {"status": "unknown"}

    try:
        metadata = path.stat()

        if not stat.S_ISREG(metadata.st_mode):
            result["status"] = "invalid"

        elif not os.access(path, os.X_OK):
            result["status"] = "inaccessible"

        else:
            result["status"] = "available"

    except FileNotFoundError:
        result["status"] = "missing"

    except PermissionError:
        result["status"] = "inaccessible"

    except OSError:
        pass

    return result


GIT_INSPECTION_TIMEOUT_SECONDS = 5


def run_git_inspection(executable, directory, arguments):
    """Execute a bounded, local, read-only Git query."""

    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("GIT_")
    }

    environment.update({
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_NO_REPLACE_OBJECTS": "1",
        "LC_ALL": "C",
    })

    return subprocess.run(
        [
            executable,
            "--no-pager",
            "-C",
            str(directory),
            *arguments,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=GIT_INSPECTION_TIMEOUT_SECONDS,
        env=environment,
        check=False,
    )


def inspect_repository(directory):
    """Report the local checkout branch and full commit ID.

    Detached HEAD is a valid repository state.

    This inspection does not establish repository cleanliness,
    remote synchronization, or deployment readiness.
    """

    result = {
        "status": "unknown",
        "branch": None,
        "commit": None,
    }

    try:
        metadata = (directory / ".git").lstat()

        if not (
            stat.S_ISDIR(metadata.st_mode)
            or stat.S_ISREG(metadata.st_mode)
        ):
            result["status"] = "invalid"
            return result

    except FileNotFoundError:
        result["status"] = "missing"
        return result

    except PermissionError:
        result["status"] = "inaccessible"
        return result

    except OSError:
        return result

    executable = shutil.which("git")

    if executable is None:
        result["status"] = "unavailable"
        return result

    try:
        root = run_git_inspection(
            executable,
            directory,
            ["rev-parse", "--show-toplevel"],
        )

        if root.returncode != 0:
            return result

        root_path = Path(root.stdout.rstrip("\n"))

        if not root_path.is_absolute():
            return result

        if root_path.resolve() != directory.resolve():
            result["status"] = "invalid"
            return result

        revision = run_git_inspection(
            executable,
            directory,
            ["rev-parse", "--verify", "HEAD^{commit}"],
        )

        if revision.returncode != 0:
            return result

        commit = revision.stdout.strip()

        if re.fullmatch(
            r"(?:[0-9a-f]{40}|[0-9a-f]{64})",
            commit,
        ) is None:
            return result

        branch = run_git_inspection(
            executable,
            directory,
            ["symbolic-ref", "--quiet", "--short", "HEAD"],
        )

        if branch.returncode == 0:
            name = branch.stdout.strip()

            if not name or any(
                character.isspace()
                or ord(character) < 32
                or ord(character) == 127
                for character in name
            ):
                return result

        elif branch.returncode == 1:
            name = None

        else:
            return result

        result.update({
            "status": "available",
            "branch": name,
            "commit": commit,
        })

    except (
        OSError,
        UnicodeError,
        RuntimeError,
        ValueError,
        subprocess.SubprocessError,
    ):
        pass

    return result


def build_application_status(
    application,
    environment,
    *,
    crontab=None,
):
    """Build an independent application status record."""

    config_status, config = read_application_configuration(
        application["configuration"]
    )

    configuration = describe_configuration(
        config_status,
        config,
        environment,
    )

    if configuration["status"] == "available":
        locking = inspect_application_lock(
            application["directory"],
            config,
        )
    else:
        locking = build_lock_status()

    return {
        "directory": inspect_directory(
            application["directory"]
        ),
        "configuration": configuration,
        "python": inspect_python(
            application["directory"]
        ),
        "repository": inspect_repository(
            application["directory"]
        ),
        "locking": locking,
        "scheduler": inspect_scheduler(
            application["scheduler_command"],
            crontab,
        ),
    }


def collect_application_status(
    config_path=DEFAULT_CONFIG_PATH,
):
    """Collect application status using private configuration.

    Require Linux and validated maintenance configuration.

    Configuration errors propagate to the controller for
    sanitized reporting.

    Unimplemented inspection functions are explicitly
    identified and must not be interpreted as successful
    application readiness checks.
    """

    if platform.system() != "Linux":
        raise UnsupportedPlatformError(
            "Linux is required for application status"
        )

    config = load_maintenance_configuration(
        config_path,
        private=True,
    )

    crontab = read_current_crontab()

    applications = {
        environment: build_application_status(
            config["applications"][environment],
            environment, crontab=crontab)
        for environment in APPLICATION_ENVIRONMENTS
    }

    return {
        "configuration": {
            "schema_version": config["schema_version"],
            "status": "valid",
        },
        "maintenance": {
            "status": "not_implemented",
        },
        "applications": applications,
    }
