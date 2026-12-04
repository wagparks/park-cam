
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