
import json
import os
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

import genImageToAws
from getSnapshot import CameraCaptureError


class TestApplicationFailure(unittest.TestCase):

    @patch("genImageToAws.setupLogging")
    @patch("genImageToAws.publishToAws")
    @patch("genImageToAws.getWeather")
    @patch("genImageToAws.getSnapshot")
    def test_failed_capture_prevents_upload(
        self,
        mockSnapshot,
        mockWeather,
        mockAwsPublish,
        mockLogging
    ):

        mockSnapshot.side_effect = CameraCaptureError(
            "Simulated camera capture failure"
        )

        config = {
            "environment": "development",
            "locking": {"enabled": False},
            "aws": {
                "profile": "dogpark-dev",
                "region": "us-east-2",
                "bucket": "whitefish-dog-park-cam-dev",
                "enabled": True
            },
            "local_web": {
                "enabled": False,
                "directory": "/var/www/html/dev"
            },
            "telegram": {
                "enabled": False
            },
            "logging": {
                "level": "DEBUG"
            }
        }

        cameras = [
            {
                "name": "east",
                "awsUploadImageName": "currentImageEast.jpeg"
            },
            {
                "name": "north",
                "awsUploadImageName": "currentImageNorth.jpeg"
            }
        ]

        originalDirectory = os.getcwd()

        with tempfile.TemporaryDirectory() as tempDirectory:

            try:
                os.chdir(tempDirectory)

                Path("config.json").write_text(
                    json.dumps(config)
                )

                Path(".webcamData.json").write_text(
                    json.dumps(cameras)
                )

                Path("lastImage.txt").write_text("north")

                with self.assertRaises(CameraCaptureError):
                    genImageToAws.main()

                mockSnapshot.assert_called_once_with("east")
                mockWeather.assert_not_called()
                mockAwsPublish.assert_not_called()

            finally:
                os.chdir(originalDirectory)


if __name__ == "__main__":
    unittest.main()
