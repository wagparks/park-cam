"""Provide nonblocking application execution locking.

Use an advisory exclusive filesystem lock to prevent cooperating
application executions from overlapping when they use the same
lock file.

The lock file is retained after execution. Lock ownership is
associated with the open file descriptor, not the presence of
the file itself.

Separate development and production lock files do not coordinate
access to shared physical cameras.
"""


import errno
import fcntl
import logging
import os

from pathlib import Path
from contextlib import contextmanager


logger = logging.getLogger("parkCam.lock")


DEFAULT_LOCK_CONFIG = {
    "enabled": True,
    "lock_file": "runtime/park-cam.lock"
}


class ApplicationLockError(RuntimeError):
    """Raised when application locking fails."""
    pass


def validateLockConfig(config):

    """Merge and validate application locking configuration.

    Args:
        config: Application configuration dictionary with an optional
            locking section.

    Returns:
        A new dictionary containing default and supplied lock settings.

    Raises:
        ApplicationLockError: If enabled is not a Boolean or lock_file
            is not a nonempty string.

    The default configuration enables locking and uses
    runtime/park-cam.lock. This function does not acquire a lock
    or create filesystem entries.
    """

    lockConfig = DEFAULT_LOCK_CONFIG.copy()

    lockConfig.update(
        config.get("locking", {})
    )

    if type(lockConfig["enabled"]) is not bool:

        raise ApplicationLockError(
            "Invalid locking enabled setting"
        )

    lockFile = lockConfig["lock_file"]

    if not isinstance(lockFile, str) or not lockFile.strip():

        raise ApplicationLockError(
            "Invalid lock file configuration"
        )

    return lockConfig


@contextmanager
def applicationLock(config):

    """Provide a context manager for nonblocking exclusive locking.

    Args:
        config: Application configuration dictionary containing
            optional locking settings.

    Yields:
        True if the lock is acquired or locking is disabled.
        False if lock acquisition reports contention.

    Raises:
        ApplicationLockError: If configuration is invalid or lock
            acquisition fails for a reason other than recognized
            contention.

    Resolve relative lock paths against the application directory.
    Create the parent directory and lock file when necessary.
    Use O_NOFOLLOW when opening the lock file and request an
    exclusive, nonblocking flock.

    The caller must skip protected work when False is yielded.
    When locking is disabled, no filesystem lock is acquired.

    Release an acquired lock and close the file descriptor during
    context cleanup, including when protected work raises an exception.
    Cleanup errors may propagate.

    Retain the lock file after execution to avoid disrupting lock
    coordination between processes. Do not remove an active lock
    file as a recovery procedure.

    This is advisory locking, not a security boundary. It coordinates
    only cooperating executions using the same underlying lock file.
    """

    lockConfig = validateLockConfig(config)

    if not lockConfig["enabled"]:

        logger.warning("Application locking disabled")

        yield True
        return

    lockPath = Path(lockConfig["lock_file"])

    # Resolve relative paths against the application directory.
    if not lockPath.is_absolute():

        lockPath = (
            Path(__file__).resolve().parent / lockPath
        )

    lockHandle = None
    lockAcquired = False

    try:

        try:

            lockPath.parent.mkdir(
                mode=0o700,
                parents=True,
                exist_ok=True
            )

            lockHandle = os.open(
                lockPath,
                os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW,
                0o600
            )

            logger.debug(
                "Attempting to acquire application lock: %s",
                lockPath
            )

            fcntl.flock(
                lockHandle,
                fcntl.LOCK_EX | fcntl.LOCK_NB
            )

            lockAcquired = True

        except OSError as error:

            if (
                lockHandle is not None
                and error.errno in (
                    errno.EACCES,
                    errno.EAGAIN
                )
            ):

                logger.warning(
                    "Application already running; "
                    "skipping execution"
                )

            else:

                raise ApplicationLockError(
                    "Unable to acquire application lock: "
                    f"{type(error).__name__}"
                ) from None

        if lockAcquired:

            logger.info(
                "Application lock acquired; PID: %d",
                os.getpid()
            )

        yield lockAcquired

    finally:

        if lockHandle is not None:

            try:

                if lockAcquired:

                    fcntl.flock(
                        lockHandle,
                        fcntl.LOCK_UN
                    )

            finally:

                os.close(lockHandle)

            if lockAcquired:

                logger.debug(
                    "Application lock released; PID: %d",
                    os.getpid()
                )