
import unittest
import json
import tempfile
import requests

from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch, mock_open
from PIL import Image
from cameraManager import validateCameraConfig
from getSnapshot import captureCameraImage, CameraCaptureError, getSnapshot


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


class TestCaptureCameraImage(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        with BytesIO() as buffer:

            with Image.new(
                "RGB", (1920, 1080), "green"
            ) as image:

                image.save(
                    buffer,
                    format="JPEG",
                    quality=95
                )

            cls.jpegData = buffer.getvalue()

    def setUp(self):

        self.camera = validateCameraConfig({
            "name": "testCamera",
            "userid": "test-user",
            "password": "test-password",
            "ipAddress": "192.0.2.1",
            "awsUploadImageName": (
                "images/currentImageTest.jpeg"
            ),
            "image": {
                "sourceWidth": 1920,
                "sourceHeight": 1080,
                "crop": [0, 0, 1920, 1080]
            }
        })

        self.requestsPatch = patch(
            "getSnapshot.requests.get"
        )

        self.mockGet = self.requestsPatch.start()
        self.addCleanup(self.requestsPatch.stop)

        self.sleepPatch = patch(
            "getSnapshot.time.sleep"
        )

        self.mockSleep = self.sleepPatch.start()
        self.addCleanup(self.sleepPatch.stop)

    def createResponse(self, data, statusCode=200):

        response = Mock()
        response.status_code = statusCode
        response.content = data

        context = Mock()
        context.__enter__ = Mock(
            return_value=response
        )
        context.__exit__ = Mock(
            return_value=False
        )

        return context

    def test_successful_capture(self):

        self.mockGet.return_value = (
            self.createResponse(self.jpegData)
        )

        result = captureCameraImage(self.camera)

        self.assertEqual(result, self.jpegData)
        self.mockGet.assert_called_once()
        self.mockSleep.assert_not_called()

    def test_original_resolution_preserved(self):

        self.mockGet.return_value = (
            self.createResponse(self.jpegData)
        )

        result = captureCameraImage(self.camera)

        with Image.open(BytesIO(result)) as image:

            image.load()

            self.assertEqual(
                image.size, (1920, 1080)
            )

            self.assertEqual(image.format, "JPEG")

    def test_empty_response_rejected(self):

        self.mockGet.return_value = (
            self.createResponse(b"")
        )

        with self.assertRaises(CameraCaptureError):
            captureCameraImage(self.camera)

        self.assertEqual(self.mockGet.call_count, 3)
        self.assertEqual(self.mockSleep.call_count, 2)

    def test_invalid_jpeg_signature_rejected(self):

        self.mockGet.return_value = (
            self.createResponse(b"Invalid image")
        )

        with self.assertRaises(CameraCaptureError):
            captureCameraImage(self.camera)

        self.assertEqual(self.mockGet.call_count, 3)

    def test_corrupt_jpeg_rejected(self):

        self.mockGet.return_value = (
            self.createResponse(
                b"\xff\xd8\xff" + b"corrupt image"
            )
        )

        with self.assertRaises(CameraCaptureError):
            captureCameraImage(self.camera)

        self.assertEqual(self.mockGet.call_count, 3)

    def test_incorrect_resolution_rejected(self):

        self.camera["image"]["sourceWidth"] = 3840
        self.camera["image"]["sourceHeight"] = 2160

        self.mockGet.return_value = (
            self.createResponse(self.jpegData)
        )

        with self.assertRaises(CameraCaptureError):
            captureCameraImage(self.camera)

        self.assertEqual(self.mockGet.call_count, 3)

    def test_http_error_rejected(self):

        self.mockGet.return_value = (
            self.createResponse(b"", 503)
        )

        with self.assertRaises(CameraCaptureError):
            captureCameraImage(self.camera)

        self.assertEqual(self.mockGet.call_count, 3)

    def test_network_timeout_retries(self):

        self.mockGet.side_effect = (
            requests.exceptions.ReadTimeout
        )

        with self.assertRaises(CameraCaptureError):
            captureCameraImage(self.camera)

        self.assertEqual(self.mockGet.call_count, 3)
        self.assertEqual(self.mockSleep.call_count, 2)

    def test_successful_retry_after_timeout(self):

        self.mockGet.side_effect = [
            requests.exceptions.ReadTimeout(),
            self.createResponse(self.jpegData)
        ]

        result = captureCameraImage(self.camera)

        self.assertEqual(result, self.jpegData)
        self.assertEqual(self.mockGet.call_count, 2)
        self.mockSleep.assert_called_once()

    def test_successful_retry_after_empty_response(self):

        self.mockGet.side_effect = [
            self.createResponse(b""),
            self.createResponse(self.jpegData)
        ]

        result = captureCameraImage(self.camera)

        self.assertEqual(result, self.jpegData)
        self.assertEqual(self.mockGet.call_count, 2)
        self.mockSleep.assert_called_once()

    def test_request_timeout_configuration(self):

        self.mockGet.return_value = (
            self.createResponse(self.jpegData)
        )

        captureCameraImage(self.camera)

        arguments = self.mockGet.call_args.kwargs

        self.assertEqual(
            arguments["timeout"], (5, 10)
        )

        self.assertFalse(
            arguments["allow_redirects"]
        )

    def test_no_image_file_written(self):

        self.mockGet.return_value = (
            self.createResponse(self.jpegData)
        )

        with patch("PIL.Image.Image.save") as mockSave:

            result = captureCameraImage(self.camera)

            mockSave.assert_not_called()

        self.assertEqual(result, self.jpegData)


if __name__ == "__main__":
    unittest.main()
