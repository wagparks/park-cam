
import unittest
import requests

from io import BytesIO
from unittest.mock import Mock, patch
from PIL import Image
from cameraManager import validateCameraConfig
from getSnapshot import captureCameraImage, CameraCaptureError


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
        self.assertEqual(self.mockSleep.call_count, 2)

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
        self.assertEqual(self.mockSleep.call_count, 2)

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


    def test_image_closed_after_successful_capture(self):

        self.mockGet.return_value = (
            self.createResponse(self.jpegData)
        )

        originalOpen = Image.open
        openedImages = []

        def trackImage(*args, **kwargs):
            image = originalOpen(*args, **kwargs)
            openedImages.append(image)
            return image

        with patch(
            "getSnapshot.Image.open",
            side_effect=trackImage
        ):
            result = captureCameraImage(self.camera)

        self.assertEqual(result, self.jpegData)
        self.assertEqual(len(openedImages), 1)

        with self.assertRaises(ValueError):
            openedImages[0].getpixel((0, 0))

    def test_images_closed_after_resolution_failure(self):

        self.camera["image"]["sourceWidth"] = 3840
        self.camera["image"]["sourceHeight"] = 2160

        self.mockGet.return_value = (
            self.createResponse(self.jpegData)
        )

        originalOpen = Image.open
        openedImages = []

        def trackImage(*args, **kwargs):
            image = originalOpen(*args, **kwargs)
            openedImages.append(image)
            return image

        with patch(
            "getSnapshot.Image.open",
            side_effect=trackImage
        ):
            with self.assertRaises(CameraCaptureError):
                captureCameraImage(self.camera)

        self.assertEqual(len(openedImages), 3)

        for image in openedImages:
            with self.assertRaises(ValueError):
                image.getpixel((0, 0))

    def test_buffer_closed_after_successful_capture(self):

        self.mockGet.return_value = (
            self.createResponse(self.jpegData)
        )

        buffers = []

        def trackBuffer(*args, **kwargs):
            buffer = BytesIO(*args, **kwargs)
            buffers.append(buffer)
            return buffer

        with patch(
            "getSnapshot.BytesIO",
            side_effect=trackBuffer
        ):
            result = captureCameraImage(self.camera)

        self.assertEqual(result, self.jpegData)
        self.assertEqual(len(buffers), 1)
        self.assertTrue(buffers[0].closed)

    def test_buffers_closed_after_corrupt_jpeg(self):

        self.mockGet.return_value = (
            self.createResponse(
                bytes.fromhex("FFD8FF") + b"corrupt image"
            )
        )

        buffers = []

        def trackBuffer(*args, **kwargs):
            buffer = BytesIO(*args, **kwargs)
            buffers.append(buffer)
            return buffer

        with patch(
            "getSnapshot.BytesIO",
            side_effect=trackBuffer
        ):
            with self.assertRaises(CameraCaptureError):
                captureCameraImage(self.camera)

        self.assertEqual(len(buffers), 3)

        for buffer in buffers:
            self.assertTrue(buffer.closed)


if __name__ == "__main__":
    unittest.main()
