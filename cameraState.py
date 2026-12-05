
import json
import logging
import os
import tempfile
from uuid import uuid4

from datetime import datetime, timezone
from pathlib import Path


logger = logging.getLogger("parkCam.cameraState")


STATE_VERSION = 1

BASE_DIRECTORY = Path(__file__).resolve().parent

DEFAULT_STATE_CONFIG = {
    "file": "runtime/cameraState.json",
    "legacy_file": "lastImage.txt"
}

VALID_CAMERA_STATUSES = frozenset({
    "never_attempted",
    "in_progress",
    "success",
    "failure",
    "partial_failure",
    "interrupted"
})


class CameraStateError(RuntimeError):
    pass


class CameraStateCorruptionError(CameraStateError):
    pass


class CameraStateVersionError(CameraStateError):
    pass


def utcTimestamp():

    return datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")


def resolveStatePath(value):

    if not isinstance(value, str) or not value.strip():

        raise CameraStateError(
            "Invalid camera state file path"
        )

    path = Path(value)

    if not path.is_absolute():

        path = BASE_DIRECTORY / path

    return path.resolve()


def getStatePaths(config):

    configuredState = config.get("camera_state", {})

    if not isinstance(configuredState, dict):

        raise CameraStateError(
            "Invalid camera state configuration"
        )

    stateConfig = DEFAULT_STATE_CONFIG.copy()
    stateConfig.update(configuredState)

    statePath = resolveStatePath(
        stateConfig["file"]
    )

    legacyPath = resolveStatePath(
        stateConfig["legacy_file"]
    )

    if statePath == legacyPath:

        raise CameraStateError(
            "State and legacy files must be different"
        )

    return statePath, legacyPath


def createCameraStatistics():

    return {
        "lastAttempt": None,
        "lastSuccess": None,
        "lastAwsSuccess": None,
        "consecutiveFailures": 0,
        "totalAttempts": 0,
        "totalSuccesses": 0,
        "totalFailures": 0,
        "status": "never_attempted",
        "lastError": None
    }


def createInitialState(cameras):

    return {
        "version": STATE_VERSION,
        "lastAttemptedCamera": None,
        "lastSuccessfulCamera": None,
        "lastAwsSuccessfulCamera": None,
        "cameras": {
            camera["name"]: createCameraStatistics()
            for camera in cameras
        }
    }


def synchronizeCameras(state, cameras):

    for camera in cameras:

        name = camera["name"]

        if name not in state["cameras"]:

            state["cameras"][name] = (
                createCameraStatistics()
            )

            logger.info(
                "Initialized state for camera: %s",
                name
            )

    return state


def synchronizeDirectory(directory):

    directoryHandle = os.open(
        directory,
        os.O_RDONLY | os.O_DIRECTORY
    )

    try:

        os.fsync(directoryHandle)

    finally:

        os.close(directoryHandle)


def saveCameraState(state, statePath):

    statePath = Path(statePath)
    temporaryPath = None

    try:

        statePath.parent.mkdir(
            mode=0o700,
            parents=True,
            exist_ok=True
        )

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=statePath.parent,
            prefix=f".{statePath.name}.",
            suffix=".tmp",
            delete=False
        ) as temporaryFile:

            temporaryPath = Path(
                temporaryFile.name
            )

            json.dump(
                state,
                temporaryFile,
                indent=4,
                allow_nan=False
            )

            temporaryFile.write("\n")

            temporaryFile.flush()

            os.fsync(temporaryFile.fileno())

        os.replace(
            temporaryPath,
            statePath
        )

        synchronizeDirectory(
            statePath.parent
        )

        logger.debug(
            "Camera state saved: %s",
            statePath
        )

    except (OSError, TypeError, ValueError) as error:

        logger.error(
            "Unable to save camera state: %s",
            type(error).__name__
        )

        raise CameraStateError(
            "Unable to save camera state: "
            f"{type(error).__name__}"
        ) from None

    finally:

        if temporaryPath is not None:

            try:

                temporaryPath.unlink(
                    missing_ok=True
                )

            except OSError as error:

                logger.warning(
                    "Unable to remove temporary state file: %s",
                    type(error).__name__
                )

def validateTimestamp(value):

    if value is None:
        return

    if not isinstance(value, str) or not value.endswith("Z"):

        raise CameraStateCorruptionError(
            "Invalid state timestamp"
        )

    try:

        datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

    except ValueError:

        raise CameraStateCorruptionError(
            "Invalid state timestamp"
        ) from None

def validateCameraStatistics(statistics):

    if not isinstance(statistics, dict):

        raise CameraStateCorruptionError(
            "Invalid camera statistics"
        )

    requiredFields = set(createCameraStatistics())

    if not requiredFields.issubset(statistics):

        raise CameraStateCorruptionError(
            "Missing camera statistics fields"
        )

    for field in (
        "lastAttempt",
        "lastSuccess",
        "lastAwsSuccess"
    ):

        validateTimestamp(statistics[field])

    for field in (
        "consecutiveFailures",
        "totalAttempts",
        "totalSuccesses",
        "totalFailures"
    ):

        value = statistics[field]

        if type(value) is not int or value < 0:

            raise CameraStateCorruptionError(
                f"Invalid camera counter: {field}"
            )

    status = statistics["status"]

    if (
        not isinstance(status, str)
        or status not in VALID_CAMERA_STATUSES
    ):

        raise CameraStateCorruptionError(
            "Invalid camera status"
        )

    lastError = statistics["lastError"]

    if lastError is not None and not isinstance(
        lastError, str
    ):

        raise CameraStateCorruptionError(
            "Invalid camera error field"
        )

    completedAttempts = (
        statistics["totalSuccesses"]
        + statistics["totalFailures"]
    )

    expectedAttempts = completedAttempts

    if status == "in_progress":

        expectedAttempts += 1

    if statistics["totalAttempts"] != expectedAttempts:

        raise CameraStateCorruptionError(
            "Inconsistent camera attempt counters"
        )

    if (
        statistics["consecutiveFailures"]
        > statistics["totalFailures"]
    ):

        raise CameraStateCorruptionError(
            "Inconsistent camera failure counters"
        )

def validateCameraState(state):

    if not isinstance(state, dict):

        raise CameraStateCorruptionError(
            "Invalid camera state structure"
        )

    version = state.get("version")

    if type(version) is not int:

        raise CameraStateCorruptionError(
            "Invalid camera state version"
        )

    if version != STATE_VERSION:

        raise CameraStateVersionError(
            "Unsupported camera state version"
        )

    requiredFields = {
        "version",
        "lastAttemptedCamera",
        "lastSuccessfulCamera",
        "lastAwsSuccessfulCamera",
        "cameras"
    }

    if not requiredFields.issubset(state):

        raise CameraStateCorruptionError(
            "Missing camera state fields"
        )

    cameras = state["cameras"]

    if not isinstance(cameras, dict):

        raise CameraStateCorruptionError(
            "Invalid camera state collection"
        )

    for name, statistics in cameras.items():

        if not isinstance(name, str) or not name.strip():

            raise CameraStateCorruptionError(
                "Invalid camera state name"
            )

        validateCameraStatistics(statistics)

    for field in (
        "lastAttemptedCamera",
        "lastSuccessfulCamera",
        "lastAwsSuccessfulCamera"
    ):

        value = state[field]

        if value is not None:

            if (
                not isinstance(value, str)
                or value not in cameras
            ):

                raise CameraStateCorruptionError(
                    f"Invalid camera state reference: {field}"
                )

    return state


def migrateLegacyState(state, legacyPath):

    legacyPath = Path(legacyPath)

    try:

        lastCamera = legacyPath.read_text(
            encoding="utf-8"
        ).strip()

    except FileNotFoundError:

        logger.debug(
            "No legacy camera state file found"
        )

        return state

    except (OSError, UnicodeError) as error:

        raise CameraStateError(
            "Unable to read legacy camera state: "
            f"{type(error).__name__}"
        ) from None

    if lastCamera in state["cameras"]:

        state["lastAttemptedCamera"] = lastCamera

        logger.info(
            "Migrated legacy camera rotation position: %s",
            lastCamera
        )

    else:

        logger.warning(
            "Legacy camera not recognized; "
            "starting new rotation"
        )

    return state



def loadCameraState(config, cameras):

    statePath, legacyPath = getStatePaths(config)

    try:

        with statePath.open(
            "r",
            encoding="utf-8"
        ) as stateFile:

            state = json.load(stateFile)

    except FileNotFoundError:

        logger.info(
            "Initializing new camera state"
        )

        state = createInitialState(cameras)

        migrateLegacyState(state, legacyPath)

    except (ValueError, UnicodeError) as error:

        raise CameraStateCorruptionError(
            "Unable to decode camera state: "
            f"{type(error).__name__}"
        ) from None

    except OSError as error:

        raise CameraStateError(
            "Unable to read camera state: "
            f"{type(error).__name__}"
        ) from None

    else:

        logger.debug(
            "Loaded existing camera state"
        )

    validateCameraState(state)

    synchronizeCameras(state, cameras)

    return state



def getCameraStatistics(state, cameraName):

    if cameraName not in state["cameras"]:

        raise CameraStateError(
            "Camera not found in persistent state"
        )

    return state["cameras"][cameraName]


def requireActiveAttempt(state, cameraName):

    statistics = getCameraStatistics(
        state,
        cameraName
    )

    if (
        statistics["status"] != "in_progress"
        or state["lastAttemptedCamera"] != cameraName
    ):

        raise CameraStateError(
            "Camera has no active attempt"
        )

    return statistics


def recordCameraAttempt(state, cameraName):

    validateCameraState(state)

    statistics = getCameraStatistics(
        state,
        cameraName
    )

    if any(
        camera["status"] == "in_progress"
        for camera in state["cameras"].values()
    ):

        raise CameraStateError(
            "An unfinished camera attempt already exists"
        )

    statistics["lastAttempt"] = utcTimestamp()
    statistics["totalAttempts"] += 1
    statistics["status"] = "in_progress"
    statistics["lastError"] = None

    state["lastAttemptedCamera"] = cameraName

    validateCameraState(state)

    logger.info(
        "Recorded camera attempt: %s; total attempts: %d",
        cameraName,
        statistics["totalAttempts"]
    )

    return state


def recordCameraSuccess(
    state,
    cameraName,
    awsPublished=False
):

    validateCameraState(state)

    if type(awsPublished) is not bool:

        raise CameraStateError(
            "Invalid AWS publication status"
        )

    statistics = requireActiveAttempt(
        state,
        cameraName
    )

    previousFailures = statistics["consecutiveFailures"]

    timestamp = utcTimestamp()

    statistics["lastSuccess"] = timestamp
    statistics["totalSuccesses"] += 1
    statistics["consecutiveFailures"] = 0
    statistics["status"] = "success"
    statistics["lastError"] = None

    state["lastSuccessfulCamera"] = cameraName

    if awsPublished:

        statistics["lastAwsSuccess"] = timestamp

        state["lastAwsSuccessfulCamera"] = cameraName

    validateCameraState(state)

    if previousFailures:

        logger.info(
            "Camera recovered: %s after %d consecutive failures",
            cameraName,
            previousFailures
        )

    logger.info(
        "Recorded camera success: %s; AWS published: %s",
        cameraName,
        awsPublished
    )

    return state


def recordCameraFailure(
    state,
    cameraName,
    error,
    partialFailure=False
):

    validateCameraState(state)

    if not isinstance(error, Exception):

        raise CameraStateError(
            "Invalid camera failure exception"
        )

    if type(partialFailure) is not bool:

        raise CameraStateError(
            "Invalid partial failure status"
        )

    statistics = requireActiveAttempt(
        state,
        cameraName
    )

    statistics["totalFailures"] += 1
    statistics["consecutiveFailures"] += 1

    statistics["status"] = (
        "partial_failure"
        if partialFailure
        else "failure"
    )

    statistics["lastError"] = type(error).__name__

    validateCameraState(state)

    logger.warning(
        "Recorded camera failure: %s; status: %s; "
        "consecutive failures: %d; error: %s",
        cameraName,
        statistics["status"],
        statistics["consecutiveFailures"],
        statistics["lastError"]
    )

    return state


def recoverInterruptedAttempts(state):

    validateCameraState(state)

    recoveredCameras = []

    for name, statistics in state["cameras"].items():

        if statistics["status"] != "in_progress":
            continue

        statistics["totalFailures"] += 1
        statistics["consecutiveFailures"] += 1

        statistics["status"] = "interrupted"
        statistics["lastError"] = "InterruptedExecution"

        recoveredCameras.append(name)

        logger.warning(
            "Recovered interrupted camera attempt: %s; "
            "consecutive failures: %d",
            name,
            statistics["consecutiveFailures"]
        )

    validateCameraState(state)

    return recoveredCameras


def quarantineCorruptedState(statePath):

    statePath = Path(statePath)

    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%SZ"
    )

    uniqueSuffix = uuid4().hex[:12]

    backupPath = statePath.with_name(
        f"{statePath.name}.corrupt."
        f"{timestamp}.{uniqueSuffix}"
    )

    try:

        os.replace(statePath, backupPath)

        synchronizeDirectory(statePath.parent)

    except OSError as error:

        raise CameraStateError(
            "Unable to preserve corrupted camera state: "
            f"{type(error).__name__}"
        ) from None

    logger.warning(
        "Corrupted camera state preserved: %s",
        backupPath.name
    )

    return backupPath

def cleanupOrphanedStateFiles(statePath):

    statePath = Path(statePath)

    removedCount = 0

    prefix = f".{statePath.name}."

    try:

        for candidate in statePath.parent.iterdir():

            if not (
                candidate.name.startswith(prefix)
                and candidate.name.endswith(".tmp")
            ):
                continue

            if candidate.is_symlink():
                continue

            if not candidate.is_file():
                continue

            candidate.unlink()

            removedCount += 1

            logger.debug(
                "Removed orphaned state temporary file: %s",
                candidate.name
            )

        if removedCount:

            synchronizeDirectory(statePath.parent)

    except FileNotFoundError:

        pass

    except OSError as error:

        raise CameraStateError(
            "Unable to clean temporary state files: "
            f"{type(error).__name__}"
        ) from None

    if removedCount:

        logger.info(
            "Removed %d orphaned state temporary files",
            removedCount
        )

    return removedCount


def loadAndRecoverCameraState(config, cameras):

    statePath, legacyPath = getStatePaths(config)

    cleanupOrphanedStateFiles(statePath)

    try:

        state = loadCameraState(config, cameras)

    except CameraStateCorruptionError as error:

        logger.error(
            "Camera state corruption detected: %s",
            error
        )

        quarantineCorruptedState(statePath)

        state = createInitialState(cameras)

        migrateLegacyState(state, legacyPath)

        logger.warning(
            "Camera state rebuilt; "
            "historical statistics reset"
        )

    recoveredCameras = recoverInterruptedAttempts(
        state
    )

    validateCameraState(state)

    saveCameraState(state, statePath)

    return state
