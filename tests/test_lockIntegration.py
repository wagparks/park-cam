
import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch, mock_open

import genImageToAws

from parkLock import (
    applicationLock,
    ApplicationLockError
)


class TestLockIntegration(unittest.TestCase):

    def setUp(self):

        self.tempDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempDirectory.cleanup)

        self.lockPath = (
            Path(self.tempDirectory.name)
            / "park-cam.lock"
        )

        self.config = {
            "environment": "development",
            "aws": {
                "profile": "dogpark-dev",
                "region": "us-east-2",
                "bucket": "whitefish-dog-park-cam-dev",
                "enabled": True
            },
            "local_web": {
                "enabled": False
            },
            "logging": {
                "level": "DEBUG"
            },
            "locking": {
                "enabled": True,
                "lock_file": str(self.lockPath)
            }
        }


    def runApplication(self):

        with patch(
            "genImageToAws.open",
            mock_open(read_data=json.dumps(self.config))
        ):

            with patch("genImageToAws.setupLogging"):

                genImageToAws.main()


    def test_available_lock_allows_processing(self):

        with patch(
            "genImageToAws.processWebcam"
        ) as mockProcess:

            self.runApplication()

            mockProcess.assert_called_once()


    def test_occupied_lock_prevents_processing(self):

        with applicationLock(self.config) as acquired:

            self.assertTrue(acquired)

            with patch(
                "genImageToAws.processWebcam"
            ) as mockProcess:

                self.runApplication()

                mockProcess.assert_not_called()


    def test_processing_exception_releases_lock(self):

        with patch(
            "genImageToAws.processWebcam",
            side_effect=RuntimeError(
                "Simulated processing failure"
            )
        ):

            with self.assertRaises(RuntimeError):

                self.runApplication()

        with applicationLock(self.config) as acquired:

            self.assertTrue(acquired)


    def test_lock_error_prevents_processing(self):

        with patch(
            "genImageToAws.applicationLock",
            side_effect=ApplicationLockError(
                "Simulated locking failure"
            )
        ):

            with patch(
                "genImageToAws.processWebcam"
            ) as mockProcess:

                with self.assertRaises(
                    ApplicationLockError
                ):

                    self.runApplication()

                mockProcess.assert_not_called()


    def test_lock_held_during_processing(self):

        def simulatedProcessing(config, startTime):

            with applicationLock(config) as acquired:

                self.assertFalse(acquired)

        with patch(
            "genImageToAws.processWebcam",
            side_effect=simulatedProcessing
        ) as mockProcess:

            self.runApplication()

            mockProcess.assert_called_once()

        with applicationLock(self.config) as acquired:

            self.assertTrue(acquired)


if __name__ == "__main__":
    unittest.main()