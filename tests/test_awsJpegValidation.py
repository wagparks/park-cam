import io
import unittest

from contextlib import closing
from unittest.mock import patch

from PIL import Image

from publishToAws import (
    validateJpegData,
    AwsPublishingError
)


class TestAwsJpegValidation(unittest.TestCase):

    def setUp(self):

        self.jpegData = self.createImage("JPEG")

    def createImage(self, imageFormat):

        with io.BytesIO() as buffer:

            with closing(
                Image.new("RGB", (1024, 768), "green")
            ) as image:

                image.save(buffer, format=imageFormat)

            return buffer.getvalue()

    def test_valid_jpeg(self):

        self.assertEqual(
            validateJpegData(self.jpegData),
            self.jpegData
        )

    def test_original_bytes_returned(self):

        self.assertIs(
            validateJpegData(self.jpegData),
            self.jpegData
        )

    def test_empty_bytes(self):

        with self.assertRaises(AwsPublishingError):
            validateJpegData(b"")

    def test_none_rejected(self):

        with self.assertRaises(AwsPublishingError):
            validateJpegData(None)

    def test_string_rejected(self):

        with self.assertRaises(AwsPublishingError):
            validateJpegData("image.jpeg")

    def test_bytearray_rejected(self):

        with self.assertRaises(AwsPublishingError):
            validateJpegData(bytearray(self.jpegData))

    def test_memoryview_rejected(self):

        with self.assertRaises(AwsPublishingError):
            validateJpegData(memoryview(self.jpegData))

    def test_integer_rejected(self):

        with self.assertRaises(AwsPublishingError):
            validateJpegData(123)

    def test_invalid_image_data(self):

        with self.assertRaises(AwsPublishingError):
            validateJpegData(b"Not an image")

    def test_invalid_jpeg_header(self):

        with self.assertRaises(AwsPublishingError):
            validateJpegData(b"\xff\xd8\xffinvalid")

    def test_truncated_jpeg(self):

        with self.assertRaises(AwsPublishingError):
            validateJpegData(
                self.jpegData[:len(self.jpegData) // 2]
            )

    def test_png_rejected(self):

        with self.assertRaises(AwsPublishingError):
            validateJpegData(self.createImage("PNG"))

    def test_gif_rejected(self):

        with self.assertRaises(AwsPublishingError):
            validateJpegData(self.createImage("GIF"))

    def test_image_resources_closed_on_success(self):

        openedImages = []
        openedBuffers = []
        originalOpen = Image.open

        def trackedOpen(buffer, *args, **kwargs):

            image = originalOpen(buffer, *args, **kwargs)
            openedImages.append(image)
            openedBuffers.append(buffer)

            return image

        with patch(
            "publishToAws.Image.open",
            side_effect=trackedOpen
        ):

            validateJpegData(self.jpegData)

        self.assertEqual(len(openedImages), 2)

        for image in openedImages:

            with self.assertRaises(ValueError):
                image.getpixel((0, 0))

        for buffer in openedBuffers:
            self.assertTrue(buffer.closed)

    def test_resources_closed_on_format_failure(self):

        openedImages = []
        openedBuffers = []
        originalOpen = Image.open
        pngData = self.createImage("PNG")

        def trackedOpen(buffer, *args, **kwargs):

            image = originalOpen(buffer, *args, **kwargs)
            openedImages.append(image)
            openedBuffers.append(buffer)

            return image

        with patch(
            "publishToAws.Image.open",
            side_effect=trackedOpen
        ):

            with self.assertRaises(AwsPublishingError):
                validateJpegData(pngData)

        self.assertEqual(len(openedImages), 1)

        with self.assertRaises(ValueError):
            openedImages[0].getpixel((0, 0))

        self.assertTrue(openedBuffers[0].closed)

    def test_resources_closed_on_decode_failure(self):

        openedImages = []
        openedBuffers = []
        originalOpen = Image.open

        def trackedOpen(buffer, *args, **kwargs):

            image = originalOpen(buffer, *args, **kwargs)
            openedImages.append(image)
            openedBuffers.append(buffer)

            if len(openedImages) == 2:

                def failedLoad():
                    raise OSError("Simulated decode failure")

                image.load = failedLoad

            return image

        with patch(
            "publishToAws.Image.open",
            side_effect=trackedOpen
        ):

            with self.assertRaises(AwsPublishingError):
                validateJpegData(self.jpegData)

        self.assertEqual(len(openedImages), 2)

        del openedImages[1].load

        for image in openedImages:

            with self.assertRaises(ValueError):
                image.getpixel((0, 0))

        for buffer in openedBuffers:
            self.assertTrue(buffer.closed)


if __name__ == "__main__":
    unittest.main()
