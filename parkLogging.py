
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setupLogging(config):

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
