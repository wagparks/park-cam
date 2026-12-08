"""Configure application logging and bounded log rotation.

Provide a shared application logger with console and rotating
file handlers. Store application logs relative to the module
directory so logging does not depend on the working directory.

Logging configuration is process-local. Existing handlers are
reused to avoid duplicate output during repeated initialization.
"""


import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setupLogging(config):

    """Configure and return the shared parkCam logger.

    Args:
        config: Application configuration dictionary containing an
            optional logging section. The default level is INFO.

    Returns:
        The configured logging.Logger instance.

    Raises:
        ValueError: If the normalized logging level is unsupported.

    Filesystem and handler initialization errors may also propagate.

    Create the application-relative logs directory when necessary.
    Configure UTF-8 file logging with a 5 MiB rotation threshold
    and five backup files, plus a console handler.

    Disable propagation to ancestor loggers. If handlers already
    exist, return the logger without creating additional handlers.
    The logger level is updated on repeated calls, but existing
    handler levels and formatters are not reconfigured.

    The requested directory creation mode does not change permissions
    on an existing directory. Log file permissions depend on the
    operating system and process file creation settings.
    """

    logConfig = config.get("logging", {})
    logLevel = logConfig.get("level", "INFO").upper()

    if logLevel not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
        raise ValueError("Invalid logging level")

    logDirectory = Path(__file__).resolve().parent / "logs"
    logDirectory.mkdir(mode=0o700, exist_ok=True)

    logFile = logDirectory / "park-cam.log"

    logger = logging.getLogger("parkCam")
    logger.setLevel(logLevel)
    logger.propagate = False

    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    fileHandler = RotatingFileHandler(
        logFile,
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8"
    )

    fileHandler.setLevel(logLevel)
    fileHandler.setFormatter(formatter)

    consoleHandler = logging.StreamHandler()
    consoleHandler.setLevel(logLevel)
    consoleHandler.setFormatter(formatter)

    logger.addHandler(fileHandler)
    logger.addHandler(consoleHandler)

    return logger
