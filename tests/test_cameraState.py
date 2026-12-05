
import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from cameraState import (
    CameraStateError,
    CameraStateCorruptionError,
    CameraStateVersionError,
    createInitialState,
    synchronizeCameras,
    getStatePaths,
    saveCameraState,
    loadCameraState,
    validateCameraState,
    recordCameraAttempt,
    recordCameraSuccess,
    recordCameraFailure,
    recoverInterruptedAttempts,
    loadAndRecoverCameraState,
    cleanupOrphanedStateFiles
)


class TestCameraState(unittest.TestCase):

    def setUp(self):

        self.temporaryDirectory = tempfile.TemporaryDirectory()

        self.addCleanup(
            self.temporaryDirectory.cleanup
        )

        self.directory = Path(
            self.temporaryDirectory.name
        )

        self.statePath = self.directory / "cameraState.json"
        self.legacyPath = self.directory / "lastImage.txt"

        self.config = {
            "camera_state": {
                "file": str(self.statePath),
                "legacy_file": str(self.legacyPath)
            }
        }

        self.cameras = [
            {"name": "east"},
            {"name": "north"}
        ]

        self.state = createInitialState(self.cameras)

    # Initial state and camera configuration

    def test_initial_state(self):

        self.assertEqual(self.state["version"], 1)

        self.assertIsNone(
            self.state["lastAttemptedCamera"]
        )

        self.assertIsNone(
            self.state["lastSuccessfulCamera"]
        )

        self.assertIsNone(
            self.state["lastAwsSuccessfulCamera"]
        )

        self.assertEqual(
            set(self.state["cameras"]),
            {"east", "north"}
        )

        for statistics in self.state["cameras"].values():

            self.assertEqual(
                statistics["status"],
                "never_attempted"
            )

            self.assertEqual(statistics["totalAttempts"], 0)
            self.assertEqual(statistics["totalSuccesses"], 0)
            self.assertEqual(statistics["totalFailures"], 0)
            self.assertEqual(statistics["consecutiveFailures"], 0)

    def test_single_camera(self):

        state = createInitialState(
            [{"name": "east"}]
        )

        self.assertEqual(
            set(state["cameras"]),
            {"east"}
        )

    def test_multiple_cameras(self):

        cameras = [
            {"name": "east"},
            {"name": "north"},
            {"name": "pond"},
            {"name": "entrance"}
        ]

        state = createInitialState(cameras)

        self.assertEqual(
            len(state["cameras"]),
            4
        )

    def test_new_camera_initialization(self):

        synchronizeCameras(
            self.state,
            self.cameras + [{"name": "pond"}]
        )

        self.assertEqual(
            self.state["cameras"]["pond"]["status"],
            "never_attempted"
        )

    def test_removed_camera_history_retained(self):

        recordCameraAttempt(self.state, "north")
        recordCameraSuccess(self.state, "north")

        synchronizeCameras(
            self.state,
            [{"name": "east"}]
        )

        self.assertEqual(
            self.state["cameras"]["north"]["totalSuccesses"],
            1
        )

    def test_state_and_legacy_paths_must_differ(self):

        self.config["camera_state"]["legacy_file"] = str(
            self.statePath
        )

        with self.assertRaises(CameraStateError):

            getStatePaths(self.config)

    # Atomic state saving

    def test_save_and_load_state(self):

        saveCameraState(self.state, self.statePath)

        loadedState = loadCameraState(
            self.config,
            self.cameras
        )

        self.assertEqual(
            loadedState,
            self.state
        )

    def test_state_file_permissions(self):

        saveCameraState(self.state, self.statePath)

        permissions = self.statePath.stat().st_mode & 0o777

        self.assertEqual(permissions, 0o600)

    def test_atomic_state_replacement(self):

        saveCameraState(self.state, self.statePath)

        recordCameraAttempt(self.state, "east")

        saveCameraState(self.state, self.statePath)

        loadedState = loadCameraState(
            self.config,
            self.cameras
        )

        self.assertEqual(
            loadedState["lastAttemptedCamera"],
            "east"
        )

        self.assertEqual(
            loadedState["cameras"]["east"]["status"],
            "in_progress"
        )

    def test_failed_replacement_preserves_original(self):

        saveCameraState(self.state, self.statePath)

        originalContents = self.statePath.read_bytes()

        recordCameraAttempt(self.state, "east")

        with patch(
            "cameraState.os.replace",
            side_effect=OSError("Simulated write failure")
        ):

            with self.assertRaises(CameraStateError):

                saveCameraState(
                    self.state,
                    self.statePath
                )

        self.assertEqual(
            self.statePath.read_bytes(),
            originalContents
        )

        self.assertEqual(
            list(self.directory.glob("*.tmp")),
            []
        )

    # State loading and migration

    def test_missing_state_initializes_statistics(self):

        state = loadCameraState(
            self.config,
            self.cameras
        )

        self.assertEqual(state, self.state)

        self.assertFalse(self.statePath.exists())

    def test_legacy_state_migration(self):

        self.legacyPath.write_text("north\n")

        state = loadCameraState(
            self.config,
            self.cameras
        )

        self.assertEqual(
            state["lastAttemptedCamera"],
            "north"
        )

        self.assertEqual(
            state["cameras"]["north"]["totalAttempts"],
            0
        )

    def test_unknown_legacy_camera(self):

        self.legacyPath.write_text("unknown\n")

        state = loadCameraState(
            self.config,
            self.cameras
        )

        self.assertIsNone(
            state["lastAttemptedCamera"]
        )

    def test_persistent_state_overrides_legacy(self):

        self.legacyPath.write_text("north\n")

        recordCameraAttempt(self.state, "east")
        recordCameraSuccess(self.state, "east")

        saveCameraState(self.state, self.statePath)

        state = loadCameraState(
            self.config,
            self.cameras
        )

        self.assertEqual(
            state["lastAttemptedCamera"],
            "east"
        )

    # State validation

    def test_invalid_json(self):

        self.statePath.write_text("Invalid JSON")

        with self.assertRaises(CameraStateCorruptionError):

            loadCameraState(
                self.config,
                self.cameras
            )

    def test_unsupported_version(self):

        self.state["version"] = 999

        with self.assertRaises(CameraStateVersionError):

            validateCameraState(self.state)

    def test_invalid_version_type(self):

        self.state["version"] = "1"

        with self.assertRaises(CameraStateCorruptionError):

            validateCameraState(self.state)

    def test_missing_required_field(self):

        del self.state["lastAttemptedCamera"]

        with self.assertRaises(CameraStateCorruptionError):

            validateCameraState(self.state)

    def test_negative_counter(self):

        self.state["cameras"]["east"]["totalAttempts"] = -1

        with self.assertRaises(CameraStateCorruptionError):

            validateCameraState(self.state)

    def test_boolean_counter_rejected(self):

        self.state["cameras"]["east"]["totalAttempts"] = True

        with self.assertRaises(CameraStateCorruptionError):

            validateCameraState(self.state)

    def test_inconsistent_attempt_counters(self):

        self.state["cameras"]["east"]["totalAttempts"] = 5

        with self.assertRaises(CameraStateCorruptionError):

            validateCameraState(self.state)

    def test_inconsistent_failure_counters(self):

        self.state["cameras"]["east"]["consecutiveFailures"] = 1

        with self.assertRaises(CameraStateCorruptionError):

            validateCameraState(self.state)

    def test_invalid_status(self):

        self.state["cameras"]["east"]["status"] = "unknown"

        with self.assertRaises(CameraStateCorruptionError):

            validateCameraState(self.state)

    def test_invalid_timestamp(self):

        self.state["cameras"]["east"]["lastAttempt"] = "yesterday"

        with self.assertRaises(CameraStateCorruptionError):

            validateCameraState(self.state)

    def test_invalid_camera_reference(self):

        self.state["lastAttemptedCamera"] = "unknown"

        with self.assertRaises(CameraStateCorruptionError):

            validateCameraState(self.state)

    # Camera attempt and success recording

    def test_record_attempt(self):

        recordCameraAttempt(self.state, "east")

        statistics = self.state["cameras"]["east"]

        self.assertEqual(statistics["totalAttempts"], 1)
        self.assertEqual(statistics["status"], "in_progress")
        self.assertIsNotNone(statistics["lastAttempt"])

        self.assertEqual(
            self.state["lastAttemptedCamera"],
            "east"
        )

    def test_record_success(self):

        recordCameraAttempt(self.state, "east")

        recordCameraSuccess(
            self.state,
            "east",
            awsPublished=True
        )

        statistics = self.state["cameras"]["east"]

        self.assertEqual(statistics["status"], "success")
        self.assertEqual(statistics["totalSuccesses"], 1)
        self.assertIsNotNone(statistics["lastSuccess"])
        self.assertIsNotNone(statistics["lastAwsSuccess"])

        self.assertEqual(
            self.state["lastAwsSuccessfulCamera"],
            "east"
        )

    def test_success_without_aws(self):

        recordCameraAttempt(self.state, "east")

        recordCameraSuccess(
            self.state,
            "east",
            awsPublished=False
        )

        statistics = self.state["cameras"]["east"]

        self.assertEqual(statistics["status"], "success")
        self.assertIsNone(statistics["lastAwsSuccess"])

        self.assertIsNone(
            self.state["lastAwsSuccessfulCamera"]
        )

    # Failure and recovery recording

    def test_record_failure(self):

        recordCameraAttempt(self.state, "east")

        recordCameraFailure(
            self.state,
            "east",
            RuntimeError("Simulated failure")
        )

        statistics = self.state["cameras"]["east"]

        self.assertEqual(statistics["status"], "failure")
        self.assertEqual(statistics["totalFailures"], 1)
        self.assertEqual(statistics["consecutiveFailures"], 1)
        self.assertEqual(statistics["lastError"], "RuntimeError")

    def test_partial_failure(self):

        recordCameraAttempt(self.state, "east")

        recordCameraFailure(
            self.state,
            "east",
            RuntimeError(),
            partialFailure=True
        )

        statistics = self.state["cameras"]["east"]

        self.assertEqual(
            statistics["status"],
            "partial_failure"
        )

        self.assertEqual(statistics["totalFailures"], 1)

    def test_failure_preserves_success_timestamps(self):

        recordCameraAttempt(self.state, "east")

        recordCameraSuccess(
            self.state,
            "east",
            awsPublished=True
        )

        statistics = self.state["cameras"]["east"]

        previousSuccess = statistics["lastSuccess"]
        previousAwsSuccess = statistics["lastAwsSuccess"]

        recordCameraAttempt(self.state, "east")

        recordCameraFailure(
            self.state,
            "east",
            RuntimeError()
        )

        self.assertEqual(
            statistics["lastSuccess"],
            previousSuccess
        )

        self.assertEqual(
            statistics["lastAwsSuccess"],
            previousAwsSuccess
        )

    def test_consecutive_failures_and_recovery(self):

        for _ in range(3):

            recordCameraAttempt(self.state, "east")

            recordCameraFailure(
                self.state,
                "east",
                RuntimeError()
            )

        statistics = self.state["cameras"]["east"]

        self.assertEqual(statistics["consecutiveFailures"], 3)

        recordCameraAttempt(self.state, "east")
        recordCameraSuccess(self.state, "east")

        self.assertEqual(statistics["consecutiveFailures"], 0)
        self.assertEqual(statistics["totalFailures"], 3)
        self.assertEqual(statistics["totalAttempts"], 4)
        self.assertEqual(statistics["totalSuccesses"], 1)

    def test_camera_statistics_are_independent(self):

        recordCameraAttempt(self.state, "east")

        recordCameraFailure(
            self.state,
            "east",
            RuntimeError()
        )

        recordCameraAttempt(self.state, "north")
        recordCameraSuccess(self.state, "north")

        self.assertEqual(
            self.state["cameras"]["east"]["consecutiveFailures"],
            1
        )

        self.assertEqual(
            self.state["cameras"]["north"]["consecutiveFailures"],
            0
        )

    def test_raw_exception_message_not_stored(self):

        recordCameraAttempt(self.state, "east")

        recordCameraFailure(
            self.state,
            "east",
            RuntimeError("secret-password")
        )

        self.assertNotIn(
            "secret-password",
            json.dumps(self.state)
        )

    # Invalid state transitions

    def test_success_without_attempt(self):

        with self.assertRaises(CameraStateError):

            recordCameraSuccess(self.state, "east")

    def test_failure_without_attempt(self):

        with self.assertRaises(CameraStateError):

            recordCameraFailure(
                self.state,
                "east",
                RuntimeError()
            )

    def test_unknown_camera_attempt(self):

        with self.assertRaises(CameraStateError):

            recordCameraAttempt(self.state, "unknown")

    def test_duplicate_attempt(self):

        recordCameraAttempt(self.state, "east")

        with self.assertRaises(CameraStateError):

            recordCameraAttempt(self.state, "east")

    def test_concurrent_camera_attempt(self):

        recordCameraAttempt(self.state, "east")

        with self.assertRaises(CameraStateError):

            recordCameraAttempt(self.state, "north")

    def test_success_for_wrong_camera(self):

        recordCameraAttempt(self.state, "east")

        with self.assertRaises(CameraStateError):

            recordCameraSuccess(self.state, "north")

    def test_duplicate_success(self):

        recordCameraAttempt(self.state, "east")
        recordCameraSuccess(self.state, "east")

        with self.assertRaises(CameraStateError):

            recordCameraSuccess(self.state, "east")

    def test_duplicate_failure(self):

        recordCameraAttempt(self.state, "east")

        recordCameraFailure(
            self.state,
            "east",
            RuntimeError()
        )

        with self.assertRaises(CameraStateError):

            recordCameraFailure(
                self.state,
                "east",
                RuntimeError()
            )

    # Interrupted execution recovery

    def test_interrupted_attempt_recovery(self):

        recordCameraAttempt(self.state, "north")

        recovered = recoverInterruptedAttempts(self.state)

        statistics = self.state["cameras"]["north"]

        self.assertEqual(recovered, ["north"])
        self.assertEqual(statistics["status"], "interrupted")
        self.assertEqual(statistics["totalAttempts"], 1)
        self.assertEqual(statistics["totalFailures"], 1)
        self.assertEqual(statistics["consecutiveFailures"], 1)

        self.assertEqual(
            statistics["lastError"],
            "InterruptedExecution"
        )

    def test_interrupted_attempt_not_counted_twice(self):

        recordCameraAttempt(self.state, "north")

        recoverInterruptedAttempts(self.state)

        recovered = recoverInterruptedAttempts(self.state)

        self.assertEqual(recovered, [])

        self.assertEqual(
            self.state["cameras"]["north"]["totalFailures"],
            1
        )

    def test_interrupted_recovery_persisted(self):

        recordCameraAttempt(self.state, "north")

        saveCameraState(self.state, self.statePath)

        state = loadAndRecoverCameraState(
            self.config,
            self.cameras
        )

        loadedState = loadCameraState(
            self.config,
            self.cameras
        )

        self.assertEqual(state, loadedState)

        self.assertEqual(
            loadedState["cameras"]["north"]["status"],
            "interrupted"
        )

    # Corruption recovery

    def test_corrupted_state_preserved_and_rebuilt(self):

        corruptedContents = b'{"version": 1, "cameras": '

        self.statePath.write_bytes(corruptedContents)

        state = loadAndRecoverCameraState(
            self.config,
            self.cameras
        )

        backups = list(
            self.directory.glob("cameraState.json.corrupt.*")
        )

        self.assertEqual(len(backups), 1)

        self.assertEqual(
            backups[0].read_bytes(),
            corruptedContents
        )

        self.assertEqual(state, self.state)

        self.assertTrue(self.statePath.exists())

    def test_invalid_structure_rebuilt(self):

        self.statePath.write_text('{"version": 1}')

        state = loadAndRecoverCameraState(
            self.config,
            self.cameras
        )

        self.assertEqual(state, self.state)

        self.assertEqual(
            len(list(
                self.directory.glob(
                    "cameraState.json.corrupt.*"
                )
            )),
            1
        )

    def test_unsupported_version_not_overwritten(self):

        self.state["version"] = 999

        saveCameraState(self.state, self.statePath)

        originalContents = self.statePath.read_bytes()

        with self.assertRaises(CameraStateVersionError):

            loadAndRecoverCameraState(
                self.config,
                self.cameras
            )

        self.assertEqual(
            self.statePath.read_bytes(),
            originalContents
        )

        self.assertEqual(
            list(self.directory.glob("*.corrupt.*")),
            []
        )

    def test_permission_error_not_treated_as_corruption(self):

        saveCameraState(self.state, self.statePath)

        originalContents = self.statePath.read_bytes()

        with patch(
            "cameraState.Path.open",
            side_effect=PermissionError()
        ):

            with self.assertRaises(CameraStateError) as result:

                loadAndRecoverCameraState(
                    self.config,
                    self.cameras
                )

        self.assertNotIsInstance(
            result.exception,
            CameraStateCorruptionError
        )

        self.assertEqual(
            self.statePath.read_bytes(),
            originalContents
        )

    # Orphaned temporary files

    def test_orphaned_state_files_removed(self):

        orphan = self.directory / ".cameraState.json.test.tmp"

        orphan.write_text("test")

        removed = cleanupOrphanedStateFiles(
            self.statePath
        )

        self.assertEqual(removed, 1)
        self.assertFalse(orphan.exists())

    def test_unrelated_files_preserved(self):

        protectedFiles = [
            self.statePath,
            self.directory / "lastWeather.json",
            self.directory / "park-cam.lock",
            self.directory / "cameraState.json.corrupt.test",
            self.directory / ".lastWeather.json.test.tmp",
            self.directory / "unrelated.tmp"
        ]

        for path in protectedFiles:

            path.write_text("test")

        removed = cleanupOrphanedStateFiles(
            self.statePath
        )

        self.assertEqual(removed, 0)

        for path in protectedFiles:

            self.assertTrue(path.exists())

    def test_orphaned_symlink_preserved(self):

        target = self.directory / "protected.txt"

        target.write_text("protected")

        symlink = self.directory / ".cameraState.json.link.tmp"

        symlink.symlink_to(target)

        removed = cleanupOrphanedStateFiles(
            self.statePath
        )

        self.assertEqual(removed, 0)
        self.assertTrue(symlink.is_symlink())
        self.assertEqual(target.read_text(), "protected")

    def test_repeated_cleanup_safe(self):

        orphan = self.directory / ".cameraState.json.test.tmp"

        orphan.write_text("test")

        self.assertEqual(
            cleanupOrphanedStateFiles(self.statePath),
            1
        )

        self.assertEqual(
            cleanupOrphanedStateFiles(self.statePath),
            0
        )


if __name__ == "__main__":

    unittest.main()
