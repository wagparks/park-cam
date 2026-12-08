"""Manage persistent camera rotation and execution statistics.

Maintain versioned application state across scheduled executions,
including camera attempts, successful processing, successful AWS
publication, consecutive failures, and interrupted execution.

Persist state using temporary files, file synchronization, atomic
replacement, and directory synchronization. Recover unfinished
attempts and preserve corrupted state before rebuilding it.

Retain historical statistics for removed and disabled cameras.
Use the legacy rotation file only when initializing or rebuilding
state, without inventing historical success or failure statistics.

State transitions modify in-memory dictionaries. Persistence is
performed separately by the caller or recovery entry point.

The caller must hold the application lock during state loading,
recovery, modification, and persistence. This module does not
provide independent concurrency control.

Local state persistence and external AWS publication are separate
operations and cannot participate in a single atomic transaction.
An interrupted execution may therefore have published an image
without recording a corresponding successful state transition.
"""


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
    """Raised when camera state operations or transitions fail."""

    pass


class CameraStateCorruptionError(CameraStateError):
    """Raised when persisted camera state is malformed or inconsistent.

    Corruption is eligible for quarantine and reconstruction by the
    state recovery entry point.
    """

    pass


class CameraStateVersionError(CameraStateError):
    """Raised when the camera state schema version is unsupported.

    Unsupported versions are not treated as ordinary corruption.
    Automatic recovery must not overwrite potentially valid state
    created by an incompatible application version.
    """

    pass


def utcTimestamp():

    """Return the current UTC timestamp as an ISO 8601 string.

    Use second-level precision and a trailing Z timezone indicator.
    The timestamp represents wall-clock time, not monotonic time.
    """

    return datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")


def resolveStatePath(value):

    """Resolve a configured state file path.

    Args:
        value: Nonempty string containing an absolute or relative path.

    Returns:
        A resolved absolute pathlib.Path instance.

    Raises:
        CameraStateError: If the configured value is not a nonempty
            string.

    Resolve relative paths against the application directory rather
    than the current working directory.

    Path resolution errors may propagate. No files or directories
    are created by this function.
    """

    if not isinstance(value, str) or not value.strip():

        raise CameraStateError(
            "Invalid camera state file path"
        )

    path = Path(value)

    if not path.is_absolute():

        path = BASE_DIRECTORY / path

    return path.resolve()


def getStatePaths(config):

    """Return the configured persistent and legacy state paths.

    Args:
        config: Application configuration dictionary containing
            optional camera_state settings.

    Returns:
        A tuple containing the resolved persistent state path and
        resolved legacy state path, in that order.

    Raises:
        CameraStateError: If the state configuration is invalid,
            a path value is invalid, or both paths resolve to the
            same location.

    Default to runtime/cameraState.json and lastImage.txt relative
    to the application directory.

    This function checks the two state paths against each other.
    Broader runtime path collision validation is performed by
    the application configuration module.
    """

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

    """Create an independent initial statistics dictionary.

    Initialize timestamps and the last error to None, counters to
    zero, and status to never_attempted.

    Return a new dictionary for each camera so statistics are not
    shared between camera entries.
    """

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

    """Create an empty versioned camera state structure.

    Args:
        cameras: Validated camera configuration collection.

    Returns:
        A new state dictionary containing the current schema version,
        empty global camera references, and initial statistics for
        every configured camera.

    Include disabled cameras in the state collection. No historical
    attempts, successes, failures, or AWS publications are inferred.

    This function does not read or write persistent files.
    """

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

    """Add newly configured cameras to existing state.

    Args:
        state: Existing camera state dictionary.
        cameras: Current validated camera configurations.

    Returns:
        The same state dictionary after in-place synchronization.

    Initialize statistics for camera names not already present.
    Preserve existing statistics and retain entries for cameras
    that have been removed or disabled.

    Camera names are matched exactly. Renaming a camera creates
    a new statistics entry rather than transferring its history.

    This function does not persist the updated state.
    """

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

    """Synchronize directory metadata to the underlying filesystem.

    Args:
        directory: Directory path to synchronize.

    Open the directory using a directory file descriptor, call
    fsync, and close the descriptor during cleanup.

    Use this operation after file replacement, quarantine, or
    temporary file removal to improve metadata durability.

    Filesystem errors propagate to the caller. Successful fsync
    does not guarantee protection against physical storage failure
    or every possible power-loss scenario.
    """

    directoryHandle = os.open(
        directory,
        os.O_RDONLY | os.O_DIRECTORY
    )

    try:

        os.fsync(directoryHandle)

    finally:

        os.close(directoryHandle)


def saveCameraState(state, statePath):

    """Persist camera state using atomic file replacement.

    Args:
        state: Camera state dictionary to serialize.
        statePath: Destination path for the persistent JSON file.

    Raises:
        CameraStateError: If serialization or filesystem operations
            fail with a recognized exception.

    Create the destination directory when necessary. Write JSON
    to a uniquely named temporary file in the destination directory,
    using UTF-8 encoding, indentation, and strict finite JSON values.

    Flush and synchronize the temporary file before replacing the
    destination with os.replace. Synchronize the parent directory
    after replacement to improve persistence of directory metadata.

    Using the same directory allows replacement without crossing
    filesystem boundaries.

    Attempt to remove the temporary file during cleanup. Log cleanup
    errors without replacing the primary exception.

    The caller is responsible for validating state and holding the
    application lock. This function does not validate the complete
    state schema or acquire a lock.

    Atomic replacement prevents ordinary readers from observing a
    partially written destination file. It does not guarantee that
    a reported save failure leaves the previous file unchanged:
    replacement may succeed before directory synchronization fails.

    Local state persistence is not atomic with AWS publication.
    Storage hardware and filesystem failures remain possible.
    """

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

    """Validate an optional persisted timestamp.

    Args:
        value: None or an ISO-compatible timestamp string ending in Z.

    Raises:
        CameraStateCorruptionError: If the value is not None and
            cannot be parsed using the required representation.

    Require the trailing Z marker and validate parsing with
    datetime.fromisoformat after replacing Z with a UTC offset.

    This function checks representation and parseability. It does
    not validate timestamp ordering, freshness, or relationships
    between camera events.
    """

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

    """Validate one camera's persisted statistics.

    Args:
        statistics: Dictionary containing per-camera state fields.

    Raises:
        CameraStateCorruptionError: If required fields, timestamps,
            counters, status, error type, or counter relationships
            are invalid.

    Require the standard statistics fields while permitting
    additional fields.

    Require nonnegative integer counters, excluding Boolean values.
    Validate timestamps, recognized status values, and an optional
    string lastError field.

    Enforce the attempt accounting invariant:

        totalAttempts = totalSuccesses + totalFailures

    For an in_progress camera, allow exactly one additional attempt
    that has not yet been recorded as a success or failure.

    Require consecutiveFailures not to exceed totalFailures.

    Validation does not modify statistics or establish that every
    recorded event actually occurred. Timestamp chronology and all
    possible status-to-field relationships are not checked.
    """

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

    """Validate the versioned persistent camera state structure.

    Args:
        state: Camera state dictionary to validate.

    Returns:
        The original state dictionary after successful validation.

    Raises:
        CameraStateCorruptionError: If required fields, camera
            statistics, references, or version representation
            are invalid.
        CameraStateVersionError: If the integer schema version
            differs from the supported version.

    Validate each camera's statistics and require global camera
    references to be None or names present in the state collection.

    Permit additional fields and retained historical camera entries.
    Validation does not require state entries to match only the
    currently configured or enabled cameras.

    Unsupported schema versions are distinguished from corruption
    so recovery does not automatically replace incompatible state.

    This function does not persist, repair, or synchronize state
    with the current camera configuration.
    """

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

    """Import a legacy camera rotation position.

    Args:
        state: Camera state dictionary to update.
        legacyPath: Path to the legacy rotation text file.

    Returns:
        The same state dictionary, with its rotation position
        updated when the legacy camera name is recognized.

    Raises:
        CameraStateError: If the legacy file exists but cannot
            be read or decoded.

    Treat a missing legacy file as normal. Read and strip the
    legacy camera name, and use it as lastAttemptedCamera only
    when that exact name exists in the state collection.

    An unrecognized name does not change the rotation position.

    Do not infer attempts, successes, failures, timestamps, or AWS
    publication history from the legacy file.

    The legacy file is not modified or deleted. This function
    does not persist the resulting state.
    """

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

    """Load existing state or initialize a new state dictionary.

    Args:
        config: Application configuration containing state paths.
        cameras: Current validated camera configurations.

    Returns:
        Validated state synchronized with the configured cameras.

    Raises:
        CameraStateCorruptionError: If existing state cannot be
            decoded or fails structural validation.
        CameraStateVersionError: If the stored version is unsupported.
        CameraStateError: If state or legacy data cannot be read
            because of a recognized filesystem error.

    When the state file is absent, create initial state and attempt
    to import the legacy rotation position.

    Validate loaded or initialized state, then add newly configured
    cameras without discarding historical entries.

    This function does not quarantine corrupted state, recover
    unfinished attempts, or save the resulting state. Those
    responsibilities belong to the recovery entry point.

    The caller must coordinate access using the application lock.
    """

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

    """Return the mutable statistics dictionary for a camera.

    Args:
        state: Camera state dictionary.
        cameraName: Exact camera name to look up.

    Returns:
        The existing statistics dictionary, not a copy.

    Raises:
        CameraStateError: If the camera is absent from persistent state.

    The caller is responsible for maintaining state invariants when
    modifying the returned dictionary.
    """

    if cameraName not in state["cameras"]:

        raise CameraStateError(
            "Camera not found in persistent state"
        )

    return state["cameras"][cameraName]


def requireActiveAttempt(state, cameraName):

    """Require an active attempt for the specified camera.

    Args:
        state: Camera state dictionary.
        cameraName: Exact camera name.

    Returns:
        The existing mutable camera statistics dictionary.

    Raises:
        CameraStateError: If the camera is unknown, its status is
            not in_progress, or it is not lastAttemptedCamera.

    Use this guard before recording a success or failure to prevent
    completing an attempt that was never started or belongs to
    another camera.
    """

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

    """Start a new camera attempt and advance the rotation position.

    Args:
        state: Validated camera state dictionary.
        cameraName: Exact name of the selected camera.

    Returns:
        The same state dictionary after an in-place transition.

    Raises:
        CameraStateError: If the camera is unknown or any unfinished
            camera attempt already exists.

    State validation errors may also propagate.

    Validate state before and after the transition. Record the UTC
    attempt timestamp, increment totalAttempts, set status to
    in_progress, clear lastError, and update lastAttemptedCamera.

    Preserve previous success timestamps and failure counters until
    the attempt outcome is known.

    The caller must persist this transition before starting camera
    capture or other external work. This allows subsequent recovery
    to recognize an interrupted execution and continue rotation.

    This function does not write state to disk.
    """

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

    """Complete an active camera attempt successfully.

    Args:
        state: Validated camera state dictionary.
        cameraName: Exact name of the camera being completed.
        awsPublished: Boolean indicating whether the caller confirmed
            successful required AWS publication.

    Returns:
        The same state dictionary after an in-place transition.

    Raises:
        CameraStateError: If the publication flag is invalid or
            the camera does not have the required active attempt.

    State validation errors may also propagate.

    Update lastSuccess, increment totalSuccesses, reset consecutive
    failures, set status to success, and clear lastError.

    Update the global lastSuccessfulCamera reference. If awsPublished
    is True, also update lastAwsSuccess and lastAwsSuccessfulCamera.

    When AWS publication is disabled, a successful processing
    attempt can be recorded without changing AWS success history.

    Log recovery when the camera previously had consecutive failures.

    This function trusts the caller's publication result and does not
    contact AWS. It does not persist the updated state.
    """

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

    """Complete an active camera attempt with a failure.

    Args:
        state: Validated camera state dictionary.
        cameraName: Exact name of the camera being completed.
        error: Exception describing the failed operation.
        partialFailure: Boolean indicating whether the caller
            classified the outcome as a partial failure.

    Returns:
        The same state dictionary after an in-place transition.

    Raises:
        CameraStateError: If the error or partial failure flag is
            invalid, or the camera has no matching active attempt.

    State validation errors may also propagate.

    Increment totalFailures and consecutiveFailures. Set status to
    failure or partial_failure according to the supplied flag.

    Store only the exception class name in lastError rather than
    the raw exception message.

    Preserve previous success timestamps, AWS success references,
    and the rotation position established when the attempt began.

    The caller determines whether confirmed partial publication
    occurred. This function does not inspect AWS objects or undo
    external side effects.

    This function does not persist the updated state.
    """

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

    """Convert unfinished attempts into interrupted failures.

    Args:
        state: Validated camera state dictionary.

    Returns:
        A list of camera names whose unfinished attempts were
        recovered.

    Validate state before and after recovery.

    For every camera with status in_progress, increment totalFailures
    and consecutiveFailures, set status to interrupted, and record
    InterruptedExecution as lastError.

    Do not increment totalAttempts again because the attempt was
    already recorded before execution began.

    Preserve existing success history and global rotation references.
    Repeated recovery does not recount attempts already marked
    interrupted.

    The caller must hold the application lock and ensure that no
    previous execution is still actively using this state.

    Recovery does not determine whether an interrupted execution
    completed any external publication before termination.

    This function modifies state in place but does not persist it.
    """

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

    """Preserve a corrupted state file under a unique backup name.

    Args:
        statePath: Path to the corrupted persistent state file.

    Returns:
        The pathlib.Path of the quarantined file.

    Raises:
        CameraStateError: If file replacement or directory
            synchronization fails.

    Rename the original file in its existing directory using a
    .corrupt suffix, UTC timestamp, and random identifier.

    Synchronize the parent directory after replacement.

    Preserve the original file contents for later investigation
    rather than deleting or overwriting corrupted data.

    A failure during directory synchronization may occur after
    the original file has already been renamed.

    This function does not rebuild state, inspect backup contents,
    or apply backup retention policies. The caller must hold the
    application lock.
    """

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

    """Remove abandoned temporary camera state files.

    Args:
        statePath: Destination path used for persistent state.

    Returns:
        The number of matching temporary files removed.

    Raises:
        CameraStateError: If a recognized filesystem cleanup or
            directory synchronization error occurs.

    Inspect the state directory for regular files whose names
    match the temporary-file prefix and .tmp suffix used by
    saveCameraState.

    Skip symbolic links, directories, and unrelated filenames.
    Synchronize directory metadata after removals.

    Treat FileNotFoundError as a nonfatal condition.

    The caller must hold the application lock. Matching files
    are assumed to be abandoned; their age and process ownership
    are not independently checked.

    This function does not remove corrupted-state backups or
    attempt to restore state from temporary files.
    """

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

    """Prepare persistent camera state for a new execution.

    Args:
        config: Validated application configuration.
        cameras: Current validated camera configurations.

    Returns:
        Validated, recovered, and persisted camera state.

    Remove abandoned state temporary files before loading state.

    If state is corrupted, quarantine the original file, create
    new statistics, and attempt to restore the legacy rotation
    position. Historical statistics are reset during reconstruction.

    Do not automatically rebuild state when the schema version is
    unsupported or when ordinary filesystem access fails.

    Recover all unfinished attempts as interrupted failures,
    validate the resulting state, and save it before returning.

    Persist state even when no interrupted attempts were found.
    This ensures initialization, migration, and newly configured
    camera entries are saved.

    Configuration, validation, quarantine, recovery, and persistence
    errors may propagate and must prevent normal execution from
    continuing with unreliable state.

    The caller must hold the application lock throughout this
    operation and subsequent state transitions.

    This function does not contact cameras or AWS, and does not
    reconcile external publication with local execution history.
    """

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
