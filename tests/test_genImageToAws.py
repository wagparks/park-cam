import json
import tempfile
import unittest

from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import genImageToAws

from applicationConfig import ApplicationConfigurationError
from cameraManager import validateCameraConfigurations
from getSnapshot import CameraCaptureError
from getWeather import unavailableWeather
from imageProcessor import ImageProcessingError
from publishToAws import AwsPublishingError


class TestMainApplication(unittest.TestCase):

    def setUp(self):
        self.tempDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempDirectory.cleanup)

        self.baseDirectory = Path(
            self.tempDirectory.name
        ).resolve()

        self.statePath = (
            self.baseDirectory / "runtime/cameraState.json"
        )

        self.legacyPath = (
            self.baseDirectory / "lastImage.txt"
        )

        self.config = {
            "environment": "development",
            "aws": {
                "enabled": True,
                "profile": "dogpark-dev",
                "region": "us-east-2",
                "bucket": "whitefish-dog-park-cam-dev"
            },
            "locking": {
                "enabled": True,
                "lock_file": str(
                    self.baseDirectory / "runtime/park-cam.lock"
                )
            },
            "weather": {
                "enabled": True,
                "cache_file": str(
                    self.baseDirectory / "runtime/lastWeather.json"
                )
            },
            "camera_state": {
                "file": str(self.statePath),
                "legacy_file": str(self.legacyPath)
            },
            "image_processing": {
                "output_width": 1024,
                "output_height": 768
            }
        }

        self.cameras = validateCameraConfigurations([
            {
                "name": "east",
                "userid": "test-user",
                "password": "test-password",
                "ipAddress": "192.0.2.10",
                "awsUploadImageName":
                    "images/currentImageEast.jpeg"
            },
            {
                "name": "north",
                "userid": "test-user",
                "password": "test-password",
                "ipAddress": "192.0.2.11",
                "awsUploadImageName":
                    "images/currentImageNorth.jpeg"
            }
        ])

        self.acquired = True

        @contextmanager
        def simulatedLock(config):
            yield self.acquired

        self.startPatch(
            "genImageToAws.BASE_DIRECTORY",
            self.baseDirectory
        )

        self.mockConfig = self.startPatch(
            "genImageToAws.loadValidatedApplicationConfig",
            return_value=self.config
        )

        self.mockLock = self.startPatch(
            "genImageToAws.applicationLock",
            side_effect=simulatedLock
        )

        self.mockLogging = self.startPatch(
            "genImageToAws.setupLogging"
        )

        self.mockCameras = self.startPatch(
            "genImageToAws.loadCameraConfigurations",
            return_value=self.cameras
        )

        self.mockCleanup = self.startPatch(
            "genImageToAws.cleanupOrphanedWeatherCacheFiles"
        )

        self.mockCapture = self.startPatch(
            "genImageToAws.captureCameraImage",
            return_value=b"synthetic-camera-image"
        )

        self.mockWeather = self.startPatch(
            "genImageToAws.getWeather",
            return_value=unavailableWeather()
        )

        self.mockProcess = self.startPatch(
            "genImageToAws.processCameraImage",
            return_value=b"synthetic-processed-image"
        )

        self.mockPublish = self.startPatch(
            "genImageToAws.publishImageToAws",
            side_effect=self.simulatedPublish
        )

    def startPatch(self, target, *args, **kwargs):
        patcher = patch(target, *args, **kwargs)
        result = patcher.start()
        self.addCleanup(patcher.stop)
        return result

    def simulatedPublish(self, imageData, camera, config):
        if not config["aws"]["enabled"]:
            return ()

        return (
            camera["awsUploadImageName"],
            "images/currentImage.jpeg"
        )

    def readState(self):
        return json.loads(
            self.statePath.read_text(encoding="utf-8")
        )

    def test_successful_execution(self):
        genImageToAws.main()

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "success")
        self.assertEqual(east["totalAttempts"], 1)
        self.assertEqual(east["totalSuccesses"], 1)
        self.assertEqual(east["totalFailures"], 0)
        self.assertEqual(state["lastAttemptedCamera"], "east")
        self.assertEqual(state["lastSuccessfulCamera"], "east")
        self.assertEqual(state["lastAwsSuccessfulCamera"], "east")
        self.assertIsNotNone(east["lastAwsSuccess"])

    def test_successful_offline_execution(self):
        self.config["aws"]["enabled"] = False

        genImageToAws.main()

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "success")
        self.assertEqual(east["totalSuccesses"], 1)
        self.assertIsNone(east["lastAwsSuccess"])
        self.assertIsNone(state["lastAwsSuccessfulCamera"])

    def test_weather_unavailable_does_not_prevent_publication(self):
        genImageToAws.main()

        self.mockProcess.assert_called_once()
        self.mockPublish.assert_called_once()

        weatherData = self.mockProcess.call_args.args[2]

        self.assertEqual(weatherData["status"], "unavailable")

        self.assertEqual(
            self.readState()["cameras"]["east"]["status"],
            "success"
        )

    def test_camera_rotation(self):
        genImageToAws.main()
        genImageToAws.main()
        genImageToAws.main()

        selected = [
            call.args[0]["name"]
            for call in self.mockCapture.call_args_list
        ]

        self.assertEqual(
            selected,
            ["east", "north", "east"]
        )

        state = self.readState()

        self.assertEqual(
            state["cameras"]["east"]["totalSuccesses"],
            2
        )

        self.assertEqual(
            state["cameras"]["north"]["totalSuccesses"],
            1
        )

    def test_legacy_rotation_migration(self):
        self.legacyPath.write_text(
            "east",
            encoding="utf-8"
        )

        genImageToAws.main()

        self.mockCapture.assert_called_once_with(
            self.cameras[1]
        )

        self.assertEqual(
            self.readState()["lastAttemptedCamera"],
            "north"
        )

        self.assertEqual(
            self.legacyPath.read_text(encoding="utf-8"),
            "east"
        )

    def test_lock_unavailable(self):
        self.acquired = False

        genImageToAws.main()

        self.mockLogging.assert_not_called()
        self.mockCameras.assert_not_called()
        self.mockCleanup.assert_not_called()
        self.mockCapture.assert_not_called()
        self.mockWeather.assert_not_called()
        self.mockProcess.assert_not_called()
        self.mockPublish.assert_not_called()

        self.assertFalse(self.statePath.exists())

    def test_invalid_configuration(self):
        self.mockConfig.side_effect = (
            ApplicationConfigurationError(
                "Simulated invalid configuration"
            )
        )

        with self.assertRaises(ApplicationConfigurationError):
            genImageToAws.main()

        self.mockLock.assert_not_called()
        self.mockLogging.assert_not_called()
        self.mockCapture.assert_not_called()

        self.assertFalse(self.statePath.exists())

    def test_absolute_camera_configuration_path(self):
        genImageToAws.main()

        self.mockCameras.assert_called_once_with(
            self.baseDirectory / ".webcamData.json"
        )

    def test_attempt_persisted_before_capture(self):

        def verifyAttempt(camera):
            state = self.readState()

            self.assertEqual(
                state["lastAttemptedCamera"],
                camera["name"]
            )

            self.assertEqual(
                state["cameras"][camera["name"]]["status"],
                "in_progress"
            )

            return b"synthetic-camera-image"

        self.mockCapture.side_effect = verifyAttempt

        genImageToAws.main()

        self.assertEqual(
            self.readState()["cameras"]["east"]["status"],
            "success"
        )

    def test_processed_image_passed_to_publisher(self):
        genImageToAws.main()

        self.mockPublish.assert_called_once_with(
            b"synthetic-processed-image",
            self.cameras[0],
            self.config
        )

    def test_weather_cleanup_receives_configuration(self):
        genImageToAws.main()

        self.mockCleanup.assert_called_once_with(
            self.config["weather"]
        )

    def test_failed_capture_prevents_upload(self):
        self.mockCapture.side_effect = CameraCaptureError(
            "Simulated camera capture failure"
        )

        with self.assertRaises(CameraCaptureError):
            genImageToAws.main()

        self.mockWeather.assert_not_called()
        self.mockProcess.assert_not_called()
        self.mockPublish.assert_not_called()

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "failure")
        self.assertEqual(east["totalAttempts"], 1)
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["totalSuccesses"], 0)
        self.assertEqual(east["lastError"], "CameraCaptureError")
        self.assertEqual(state["lastAttemptedCamera"], "east")
        self.assertIsNone(state["lastSuccessfulCamera"])


    def test_image_processing_failure(self):
        self.mockProcess.side_effect = ImageProcessingError(
            "Simulated image processing failure"
        )

        with self.assertRaises(ImageProcessingError):
            genImageToAws.main()

        self.mockPublish.assert_not_called()

        east = self.readState()["cameras"]["east"]

        self.assertEqual(east["status"], "failure")
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["totalSuccesses"], 0)
        self.assertEqual(east["lastError"], "ImageProcessingError")

    def test_complete_aws_failure(self):
        self.mockPublish.side_effect = AwsPublishingError(
            "Simulated AWS failure"
        )

        with self.assertRaises(AwsPublishingError):
            genImageToAws.main()

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "failure")
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["lastError"], "AwsPublishingError")
        self.assertIsNone(east["lastAwsSuccess"])
        self.assertIsNone(state["lastAwsSuccessfulCamera"])

    def test_partial_aws_failure(self):
        self.mockPublish.side_effect = AwsPublishingError(
            "Simulated partial AWS publication",
            uploadedObjects=("images/currentImageEast.jpeg",)
        )

        with self.assertRaises(AwsPublishingError):
            genImageToAws.main()

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "partial_failure")
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["totalSuccesses"], 0)
        self.assertEqual(east["consecutiveFailures"], 1)
        self.assertIsNone(east["lastAwsSuccess"])
        self.assertIsNone(state["lastAwsSuccessfulCamera"])

    def test_incomplete_aws_result(self):
        self.mockPublish.side_effect = None

        self.mockPublish.return_value = (
            "images/currentImageEast.jpeg",
        )

        with self.assertRaises(AwsPublishingError):
            genImageToAws.main()

        east = self.readState()["cameras"]["east"]

        self.assertEqual(east["status"], "partial_failure")
        self.assertEqual(east["totalFailures"], 1)

    def test_empty_aws_result_when_enabled(self):
        self.mockPublish.side_effect = None
        self.mockPublish.return_value = ()

        with self.assertRaises(AwsPublishingError):
            genImageToAws.main()

        east = self.readState()["cameras"]["east"]

        self.assertEqual(east["status"], "failure")
        self.assertEqual(east["totalSuccesses"], 0)

    def test_failed_camera_does_not_block_rotation(self):
        self.mockCapture.side_effect = CameraCaptureError(
            "Simulated east camera failure"
        )

        with self.assertRaises(CameraCaptureError):
            genImageToAws.main()

        self.mockCapture.side_effect = None

        genImageToAws.main()

        state = self.readState()

        self.assertEqual(state["lastAttemptedCamera"], "north")
        self.assertEqual(state["lastSuccessfulCamera"], "north")
        self.assertEqual(state["cameras"]["east"]["status"], "failure")
        self.assertEqual(state["cameras"]["north"]["status"], "success")

    def test_camera_recovers_after_failure(self):
        self.mockCapture.side_effect = CameraCaptureError(
            "Simulated camera failure"
        )

        with self.assertRaises(CameraCaptureError):
            genImageToAws.main()

        self.mockCapture.side_effect = None

        genImageToAws.main()
        genImageToAws.main()

        east = self.readState()["cameras"]["east"]

        self.assertEqual(east["status"], "success")
        self.assertEqual(east["totalAttempts"], 2)
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["totalSuccesses"], 1)
        self.assertEqual(east["consecutiveFailures"], 0)
        self.assertIsNone(east["lastError"])

    def test_interrupted_execution_recovered_next_run(self):
        self.mockCapture.side_effect = KeyboardInterrupt()

        with self.assertRaises(KeyboardInterrupt):
            genImageToAws.main()

        east = self.readState()["cameras"]["east"]

        self.assertEqual(east["status"], "in_progress")
        self.assertEqual(east["totalAttempts"], 1)

        self.mockCapture.side_effect = None

        genImageToAws.main()

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "interrupted")
        self.assertEqual(east["totalFailures"], 1)
        self.assertEqual(east["consecutiveFailures"], 1)
        self.assertEqual(state["lastAttemptedCamera"], "north")
        self.assertEqual(state["cameras"]["north"]["status"], "success")

    def test_attempt_save_failure_prevents_capture(self):
        from cameraState import CameraStateError

        with patch(
            "genImageToAws.saveCameraState",
            side_effect=CameraStateError("Simulated state write failure")
        ):
            with self.assertRaises(CameraStateError):
                genImageToAws.main()

        self.mockCapture.assert_not_called()
        self.mockWeather.assert_not_called()
        self.mockProcess.assert_not_called()
        self.mockPublish.assert_not_called()

        east = self.readState()["cameras"]["east"]

        self.assertEqual(east["status"], "never_attempted")
        self.assertEqual(east["totalAttempts"], 0)

    def test_success_save_failure_does_not_record_second_outcome(self):
        from cameraState import CameraStateError, saveCameraState

        saveCount = 0

        def simulatedSave(state, path):
            nonlocal saveCount

            saveCount += 1

            if saveCount == 2:
                raise CameraStateError("Simulated final save failure")

            saveCameraState(state, path)

        with patch(
            "genImageToAws.saveCameraState",
            side_effect=simulatedSave
        ):
            with patch(
                "genImageToAws.recordCameraFailure"
            ) as mockFailure:
                with self.assertRaises(CameraStateError):
                    genImageToAws.main()

                mockFailure.assert_not_called()

        self.mockPublish.assert_called_once()

        east = self.readState()["cameras"]["east"]

        self.assertEqual(east["status"], "in_progress")
        self.assertEqual(east["totalSuccesses"], 0)
        self.assertEqual(east["totalFailures"], 0)

    def test_previous_aws_success_preserved_after_failure(self):
        genImageToAws.main()
        genImageToAws.main()

        previousState = self.readState()

        previousSuccess = (
            previousState["cameras"]["east"]["lastAwsSuccess"]
        )

        self.mockPublish.side_effect = AwsPublishingError(
            "Simulated later publication failure"
        )

        with self.assertRaises(AwsPublishingError):
            genImageToAws.main()

        state = self.readState()
        east = state["cameras"]["east"]

        self.assertEqual(east["status"], "failure")
        self.assertEqual(east["lastAwsSuccess"], previousSuccess)
        self.assertEqual(state["lastAwsSuccessfulCamera"], "north")
        self.assertEqual(east["totalSuccesses"], 1)
        self.assertEqual(east["totalFailures"], 1)

    def test_failure_message_not_persisted(self):
        sensitiveText = "SIMULATED-PRIVATE-CREDENTIAL"

        self.mockCapture.side_effect = CameraCaptureError(
            sensitiveText
        )

        with self.assertRaises(CameraCaptureError):
            genImageToAws.main()

        persistedState = self.statePath.read_text(
            encoding="utf-8"
        )

        self.assertNotIn(sensitiveText, persistedState)

        self.assertEqual(
            self.readState()["cameras"]["east"]["lastError"],
            "CameraCaptureError"
        )


    def test_complete_execution_order(self):
        from cameraState import saveCameraState

        events = []

        @contextmanager
        def trackedLock(config):
            events.append("lock")
            try:
                yield True
            finally:
                events.append("unlock")

        def trackedSave(state, path):
            status = state["cameras"]["east"]["status"]
            events.append(f"save:{status}")
            saveCameraState(state, path)

        def trackedCapture(camera):
            events.append("capture")
            return b"synthetic-camera-image"

        def trackedWeather(config):
            events.append("weather")
            return unavailableWeather()

        def trackedProcess(*args):
            events.append("process")
            return b"synthetic-processed-image"

        def trackedPublish(*args):
            events.append("publish")
            return self.simulatedPublish(*args)

        self.mockLock.side_effect = trackedLock
        self.mockLogging.side_effect = (
            lambda config: events.append("logging")
        )
        self.mockCleanup.side_effect = (
            lambda config: events.append("cleanup")
        )
        self.mockCapture.side_effect = trackedCapture
        self.mockWeather.side_effect = trackedWeather
        self.mockProcess.side_effect = trackedProcess
        self.mockPublish.side_effect = trackedPublish

        with patch(
            "genImageToAws.saveCameraState",
            side_effect=trackedSave
        ):
            genImageToAws.main()

        self.assertEqual(
            events,
            [
                "lock",
                "logging",
                "cleanup",
                "save:in_progress",
                "capture",
                "weather",
                "process",
                "publish",
                "save:success",
                "unlock"
            ]
        )

    def test_real_lock_contention_prevents_execution(self):
        from parkLock import applicationLock

        with patch(
            "genImageToAws.applicationLock",
            new=applicationLock
        ):
            with applicationLock(self.config) as acquired:
                self.assertTrue(acquired)

                genImageToAws.main()

                self.mockLogging.assert_not_called()
                self.mockCapture.assert_not_called()
                self.mockPublish.assert_not_called()
                self.assertFalse(self.statePath.exists())

            genImageToAws.main()

        self.mockCapture.assert_called_once()

        self.assertEqual(
            self.readState()["cameras"]["east"]["status"],
            "success"
        )

    def test_real_lock_released_after_failure(self):
        from parkLock import applicationLock

        self.mockCapture.side_effect = CameraCaptureError(
            "Simulated capture failure"
        )

        with patch(
            "genImageToAws.applicationLock",
            new=applicationLock
        ):
            with self.assertRaises(CameraCaptureError):
                genImageToAws.main()

            with applicationLock(self.config) as acquired:
                self.assertTrue(acquired)

            self.mockCapture.side_effect = None

            genImageToAws.main()

        state = self.readState()

        self.assertEqual(
            state["cameras"]["east"]["status"],
            "failure"
        )

        self.assertEqual(
            state["cameras"]["north"]["status"],
            "success"
        )

    def test_real_lock_released_after_interruption(self):
        from parkLock import applicationLock

        self.mockCapture.side_effect = KeyboardInterrupt()

        with patch(
            "genImageToAws.applicationLock",
            new=applicationLock
        ):
            with self.assertRaises(KeyboardInterrupt):
                genImageToAws.main()

            with applicationLock(self.config) as acquired:
                self.assertTrue(acquired)

        self.assertEqual(
            self.readState()["cameras"]["east"]["status"],
            "in_progress"
        )

    def test_single_camera_operation(self):
        self.mockCameras.return_value = [
            self.cameras[0]
        ]

        for _ in range(3):
            genImageToAws.main()

        state = self.readState()

        self.assertEqual(
            state["cameras"]["east"]["totalSuccesses"],
            3
        )

        self.assertEqual(
            state["lastAttemptedCamera"],
            "east"
        )

        self.assertEqual(
            self.mockCapture.call_count,
            3
        )

    def test_disabled_camera_skipped(self):
        self.cameras[1]["enabled"] = False

        for _ in range(3):
            genImageToAws.main()

        state = self.readState()

        self.assertEqual(
            state["cameras"]["east"]["totalSuccesses"],
            3
        )

        self.assertEqual(
            state["cameras"]["north"]["totalAttempts"],
            0
        )

    def test_three_camera_rotation(self):
        thirdCamera = {
            "name": "pond",
            "userid": "test-user",
            "password": "test-password",
            "ipAddress": "192.0.2.12",
            "awsUploadImageName":
                "images/currentImagePond.jpeg"
        }

        cameras = validateCameraConfigurations(
            self.cameras + [thirdCamera]
        )

        self.mockCameras.return_value = cameras

        for _ in range(6):
            genImageToAws.main()

        selected = [
            call.args[0]["name"]
            for call in self.mockCapture.call_args_list
        ]

        self.assertEqual(
            selected,
            ["east", "north", "pond",
             "east", "north", "pond"]
        )

        state = self.readState()

        for name in ("east", "north", "pond"):
            self.assertEqual(
                state["cameras"][name]["totalSuccesses"],
                2
            )

        published = [
            call.args[1]["awsUploadImageName"]
            for call in self.mockPublish.call_args_list
        ]

        self.assertEqual(
            published.count("images/currentImagePond.jpeg"),
            2
        )

    def test_failure_outcome_save_failure(self):
        from cameraState import CameraStateError, saveCameraState

        saveCount = 0

        def trackedSave(state, path):
            nonlocal saveCount

            saveCount += 1

            if saveCount == 2:
                raise CameraStateError(
                    "Simulated failure outcome save error"
                )

            saveCameraState(state, path)

        self.mockCapture.side_effect = CameraCaptureError(
            "Simulated camera failure"
        )

        with patch(
            "genImageToAws.saveCameraState",
            side_effect=trackedSave
        ):
            with self.assertRaises(CameraStateError):
                genImageToAws.main()

        self.mockPublish.assert_not_called()

        east = self.readState()["cameras"]["east"]

        self.assertEqual(east["status"], "in_progress")
        self.assertEqual(east["totalAttempts"], 1)

        self.mockCapture.side_effect = None

        genImageToAws.main()

        state = self.readState()

        self.assertEqual(
            state["cameras"]["east"]["status"],
            "interrupted"
        )

        self.assertEqual(
            state["cameras"]["north"]["status"],
            "success"
        )


if __name__ == "__main__":
    unittest.main()
