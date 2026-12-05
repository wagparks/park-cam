
import unittest
import json
import tempfile

from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch, mock_open

import requests
from PIL import Image

from getSnapshot import getSnapshot, CameraCaptureError

class TestCameraCapture(unittest.TestCase):

    def setUp(self):

        self.sleepPatch = patch("getSnapshot.time.sleep")
        self.mockSleep = self.sleepPatch.start()
        self.addCleanup(self.sleepPatch.stop)

        cameraConfig = [
            {
                "name": "east",
                "ipAddress": "192.0.2.1",
                "userid": "test-user",
                "password": "test-password"
            }
        ]

        self.configPatch = patch(
            "getSnapshot.open",
            mock_open(read_data=json.dumps(cameraConfig))
        )

        self.mockConfig = self.configPatch.start()
        self.addCleanup(self.configPatch.stop)

    @patch("getSnapshot.requests.get")
    def test_empty_response(self, mockGet):

        response = Mock()
        response.status_code = 200
        response.content = b""

        mockGet.return_value.__enter__.return_value = response

        with self.assertRaises(CameraCaptureError):
            getSnapshot("east")

        self.assertEqual(mockGet.call_count, 3)
        self.assertEqual(self.mockSleep.call_count, 2)

    @patch("getSnapshot.requests.get")
    def test_invalid_jpeg(self, mockGet):

        response = Mock()
        response.status_code = 200
        response.content = b"Not a JPEG image"

        mockGet.return_value.__enter__.return_value = response

        with self.assertRaises(CameraCaptureError):
            getSnapshot("east")

        self.assertEqual(mockGet.call_count, 3)
        self.assertEqual(self.mockSleep.call_count, 2)

    @patch("getSnapshot.requests.get")
    def test_network_timeout(self, mockGet):

        mockGet.side_effect = requests.exceptions.ReadTimeout

        with self.assertRaises(CameraCaptureError):
            getSnapshot("east")

        self.assertEqual(mockGet.call_count, 3)
        self.assertEqual(self.mockSleep.call_count, 2)

    @patch("getSnapshot.requests.get")
    def test_http_error(self, mockGet):

        response = Mock()
        response.status_code = 503
        response.content = b""

        mockGet.return_value.__enter__.return_value = response

        with self.assertRaises(CameraCaptureError):
            getSnapshot("east")

        self.assertEqual(mockGet.call_count, 3)
        self.assertEqual(self.mockSleep.call_count, 2)

    @patch("getSnapshot.requests.get")
    def test_unknown_camera(self, mockGet):

        with self.assertRaises(CameraCaptureError):
            getSnapshot("nonexistent-camera")

        mockGet.assert_not_called()
        self.mockSleep.assert_not_called()

    @patch("getSnapshot.requests.get")
    def test_successful_retry(self, mockGet):

        # Generate a valid JPEG in memory.
        imageBuffer = BytesIO()

        with Image.new("RGB", (3840, 2160), "green") as image:
            image.save(imageBuffer, format="JPEG")

        # Simulate an empty first response.
        failedResponse = Mock()
        failedResponse.status_code = 200
        failedResponse.content = b""

        # Simulate a successful second response.
        successfulResponse = Mock()
        successfulResponse.status_code = 200
        successfulResponse.content = imageBuffer.getvalue()

        mockGet.return_value.__enter__.side_effect = [
            failedResponse,
            successfulResponse
        ]

        with tempfile.TemporaryDirectory() as tempDirectory:

            outputFile = Path(tempDirectory) / "camImage.jpg"

            originalSave = Image.Image.save

            def redirectSave(image, filename, *args, **kwargs):
                return originalSave(
                    image,
                    outputFile,
                    *args,
                    **kwargs
                )

            with patch.object(Image.Image, "save", redirectSave):
                result = getSnapshot("east")

            self.assertEqual(result, "camImage.jpg")
            self.assertTrue(outputFile.exists())

            with Image.open(outputFile) as image:
                self.assertEqual(image.size, (1024, 768))
                self.assertEqual(image.format, "JPEG")
                image.load()

        self.assertEqual(mockGet.call_count, 2)
        self.assertEqual(self.mockSleep.call_count, 1)


if __name__ == "__main__":
    unittest.main()
