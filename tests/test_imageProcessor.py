import unittest
import os
import logging
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime
from unittest.mock import Mock
from contextlib import closing

from getWeather import unavailableWeather

from imageProcessor import (
    DEFAULT_IMAGE_PROCESSING_CONFIG,
    validateImageProcessingConfig,
    ImageConfigurationError,
    prepareCameraImage,
    ImageProcessingError,
    applyParkBranding,
    formatWeatherText,
    applyWeatherOverlay,
    encodeJpeg,
    processCameraImage
)


from io import BytesIO
from PIL import Image, ImageDraw, ImageFont

from cameraManager import validateCameraConfig

from unittest.mock import patch


class TestImageProcessingConfiguration(unittest.TestCase):

    def setUp(self):

        self.tempDirectory = TemporaryDirectory()
        self.addCleanup(self.tempDirectory.cleanup)

        self.fontPath = (
            Path(self.tempDirectory.name) / "test-font.ttf"
        )

        self.fontPath.touch()

        self.config = {
            "image_processing": {
                "font_path": str(self.fontPath)
            }
        }

    def test_default_output_dimensions(self):

        result = validateImageProcessingConfig(self.config)

        self.assertEqual(result["output_width"], 1024)
        self.assertEqual(result["output_height"], 768)

    def test_default_jpeg_quality(self):

        result = validateImageProcessingConfig(self.config)

        self.assertEqual(result["jpeg_quality"], 90)

    def test_default_watermark_enabled(self):

        result = validateImageProcessingConfig(self.config)

        self.assertTrue(result["watermark"]["enabled"])

    def test_default_weather_overlay_enabled(self):

        result = validateImageProcessingConfig(self.config)

        self.assertTrue(result["weather_overlay"]["enabled"])

    def test_custom_output_dimensions(self):

        self.config["image_processing"].update({
            "output_width": 1280,
            "output_height": 960
        })

        result = validateImageProcessingConfig(self.config)

        self.assertEqual(result["output_width"], 1280)
        self.assertEqual(result["output_height"], 960)

    def test_custom_jpeg_quality(self):

        self.config["image_processing"]["jpeg_quality"] = 85

        result = validateImageProcessingConfig(self.config)

        self.assertEqual(result["jpeg_quality"], 85)

    def test_partial_watermark_override(self):

        self.config["image_processing"]["watermark"] = {
            "title": "Test Camera"
        }

        result = validateImageProcessingConfig(self.config)

        self.assertEqual(
            result["watermark"]["title"],
            "Test Camera"
        )

        self.assertEqual(
            result["watermark"]["subtitle"],
            DEFAULT_IMAGE_PROCESSING_CONFIG["watermark"]["subtitle"]
        )

        self.assertTrue(result["watermark"]["enabled"])

    def test_disable_watermark(self):

        self.config["image_processing"]["watermark"] = {
            "enabled": False
        }

        result = validateImageProcessingConfig(self.config)

        self.assertFalse(result["watermark"]["enabled"])

    def test_disable_weather_overlay(self):

        self.config["image_processing"]["weather_overlay"] = {
            "enabled": False
        }

        result = validateImageProcessingConfig(self.config)

        self.assertFalse(result["weather_overlay"]["enabled"])

    def test_invalid_output_dimensions(self):

        for field in ("output_width", "output_height"):

            for value in (0, -1, 4097, True, 1.5, "1024", None):

                with self.subTest(field=field, value=value):

                    config = deepcopy(self.config)
                    config["image_processing"][field] = value

                    with self.assertRaises(ImageConfigurationError):
                        validateImageProcessingConfig(config)

    def test_invalid_jpeg_quality(self):

        for value in (0, -1, 96, True, 90.5, "90", None):

            with self.subTest(value=value):

                config = deepcopy(self.config)
                config["image_processing"]["jpeg_quality"] = value

                with self.assertRaises(ImageConfigurationError):
                    validateImageProcessingConfig(config)

    def test_invalid_watermark_enabled(self):

        for value in ("true", 1, 0, None):

            with self.subTest(value=value):

                config = deepcopy(self.config)

                config["image_processing"]["watermark"] = {
                    "enabled": value
                }

                with self.assertRaises(ImageConfigurationError):
                    validateImageProcessingConfig(config)

    def test_invalid_weather_enabled(self):

        for value in ("false", 1, 0, None):

            with self.subTest(value=value):

                config = deepcopy(self.config)

                config["image_processing"]["weather_overlay"] = {
                    "enabled": value
                }

                with self.assertRaises(ImageConfigurationError):
                    validateImageProcessingConfig(config)

    def test_invalid_watermark_text(self):

        for field in ("title", "subtitle"):

            for value in ("", "   ", None, 123):

                with self.subTest(field=field, value=value):

                    config = deepcopy(self.config)

                    config["image_processing"]["watermark"] = {
                        field: value
                    }

                    with self.assertRaises(ImageConfigurationError):
                        validateImageProcessingConfig(config)

    def test_missing_font_file(self):

        self.fontPath.unlink()

        with self.assertRaises(ImageConfigurationError):
            validateImageProcessingConfig(self.config)

    def test_font_required_when_overlays_disabled(self):

        self.fontPath.unlink()

        self.config["image_processing"]["watermark"] = {
            "enabled": False
        }

        self.config["image_processing"]["weather_overlay"] = {
            "enabled": False
        }

        with self.assertRaises(ImageConfigurationError):
            validateImageProcessingConfig(self.config)

    def test_invalid_font_path(self):

        for value in ("", "   ", None, 123):

            with self.subTest(value=value):

                config = deepcopy(self.config)
                config["image_processing"]["font_path"] = value

                with self.assertRaises(ImageConfigurationError):
                    validateImageProcessingConfig(config)

    def test_unknown_configuration_field(self):

        self.config["image_processing"]["unknown_field"] = True

        with self.assertRaises(ImageConfigurationError):
            validateImageProcessingConfig(self.config)

    def test_unknown_nested_configuration_field(self):

        self.config["image_processing"]["watermark"] = {
            "unknown_field": True
        }

        with self.assertRaises(ImageConfigurationError):
            validateImageProcessingConfig(self.config)

    def test_invalid_configuration_type(self):

        self.config["image_processing"] = "invalid"

        with self.assertRaises(ImageConfigurationError):
            validateImageProcessingConfig(self.config)

    def test_original_configuration_not_modified(self):

        original = deepcopy(self.config)

        validateImageProcessingConfig(self.config)

        self.assertEqual(self.config, original)

    def test_default_configuration_not_modified(self):

        original = deepcopy(DEFAULT_IMAGE_PROCESSING_CONFIG)

        self.config["image_processing"]["watermark"] = {
            "title": "Modified Title"
        }

        validateImageProcessingConfig(self.config)

        self.assertEqual(
            DEFAULT_IMAGE_PROCESSING_CONFIG,
            original
        )

    def test_returned_configuration_is_independent(self):

        first = validateImageProcessingConfig(self.config)

        first["watermark"]["title"] = "Modified Title"

        second = validateImageProcessingConfig(self.config)

        self.assertEqual(
            second["watermark"]["title"],
            DEFAULT_IMAGE_PROCESSING_CONFIG["watermark"]["title"]
        )

class TestPrepareCameraImage(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.sourceSize = (1920, 1080)

        with BytesIO() as buffer:

            with Image.new("RGB", cls.sourceSize) as image:

                draw = ImageDraw.Draw(image)

                # Four distinct color quadrants.

                draw.rectangle(
                    (0, 0, 959, 539),
                    fill=(255, 0, 0)
                )

                draw.rectangle(
                    (960, 0, 1919, 539),
                    fill=(0, 255, 0)
                )

                draw.rectangle(
                    (0, 540, 959, 1079),
                    fill=(0, 0, 255)
                )

                draw.rectangle(
                    (960, 540, 1919, 1079),
                    fill=(255, 255, 0)
                )

                image.save(
                    buffer,
                    format="JPEG",
                    quality=95
                )

            cls.jpegData = buffer.getvalue()

    def setUp(self):

        self.imageConfig = deepcopy(
            DEFAULT_IMAGE_PROCESSING_CONFIG
        )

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

    def assertPixelColor(self, pixel, expected):

        for actualValue, expectedValue in zip(
            pixel, expected
        ):

            self.assertLessEqual(
                abs(actualValue - expectedValue),
                15
            )

    def test_default_output_dimensions(self):

        with prepareCameraImage(
            self.jpegData,
            self.camera,
            self.imageConfig
        ) as result:

            self.assertEqual(
                result.size, (1024, 768)
            )

    def test_rgb_output_mode(self):

        with prepareCameraImage(
            self.jpegData,
            self.camera,
            self.imageConfig
        ) as result:

            self.assertEqual(result.mode, "RGB")

    def test_custom_output_dimensions(self):

        self.imageConfig["output_width"] = 800
        self.imageConfig["output_height"] = 600

        with prepareCameraImage(
            self.jpegData,
            self.camera,
            self.imageConfig
        ) as result:

            self.assertEqual(result.size, (800, 600))

    def test_full_image_preserves_quadrants(self):

        with prepareCameraImage(
            self.jpegData,
            self.camera,
            self.imageConfig
        ) as result:

            self.assertPixelColor(
                result.getpixel((256, 192)),
                (255, 0, 0)
            )

            self.assertPixelColor(
                result.getpixel((768, 192)),
                (0, 255, 0)
            )

            self.assertPixelColor(
                result.getpixel((256, 576)),
                (0, 0, 255)
            )

            self.assertPixelColor(
                result.getpixel((768, 576)),
                (255, 255, 0)
            )

    def test_camera_specific_crop(self):

        quadrants = [
            ([0, 0, 960, 540], (255, 0, 0)),
            ([960, 0, 1920, 540], (0, 255, 0)),
            ([0, 540, 960, 1080], (0, 0, 255)),
            ([960, 540, 1920, 1080], (255, 255, 0))
        ]

        for crop, expectedColor in quadrants:

            with self.subTest(crop=crop):

                self.camera["image"]["crop"] = crop

                with prepareCameraImage(
                    self.jpegData,
                    self.camera,
                    self.imageConfig
                ) as result:

                    self.assertEqual(
                        result.size, (1024, 768)
                    )

                    for position in (
                        (256, 192),
                        (768, 192),
                        (256, 576),
                        (768, 576),
                        (512, 384)
                    ):

                        self.assertPixelColor(
                            result.getpixel(position),
                            expectedColor
                        )

    def test_existing_camera_resolution_and_crop(self):

        self.camera["image"] = {
            "sourceWidth": 3840,
            "sourceHeight": 2160,
            "crop": [384, 216, 3456, 1944]
        }

        with BytesIO() as buffer:

            with Image.new(
                "RGB", (3840, 2160), "green"
            ) as source:

                source.save(buffer, format="JPEG")

            sourceData = buffer.getvalue()

        with prepareCameraImage(
            sourceData,
            self.camera,
            self.imageConfig
        ) as result:

            self.assertEqual(result.size, (1024, 768))
            self.assertEqual(result.mode, "RGB")

    def test_empty_image_rejected(self):

        with self.assertRaises(ImageProcessingError):

            prepareCameraImage(
                b"",
                self.camera,
                self.imageConfig
            )

    def test_invalid_input_type_rejected(self):

        for value in (None, "image", 123):

            with self.subTest(value=value):

                with self.assertRaises(
                    ImageProcessingError
                ):

                    prepareCameraImage(
                        value,
                        self.camera,
                        self.imageConfig
                    )

    def test_corrupt_image_rejected(self):

        with self.assertRaises(ImageProcessingError):

            prepareCameraImage(
                b"\xff\xd8\xffcorrupt image",
                self.camera,
                self.imageConfig
            )

    def test_incorrect_source_resolution_rejected(self):

        self.camera["image"]["sourceWidth"] = 3840
        self.camera["image"]["sourceHeight"] = 2160

        with self.assertRaises(ImageProcessingError):

            prepareCameraImage(
                self.jpegData,
                self.camera,
                self.imageConfig
            )

    def test_non_jpeg_image_rejected(self):

        with BytesIO() as buffer:

            with Image.new(
                "RGB", self.sourceSize, "green"
            ) as source:

                source.save(buffer, format="PNG")

            pngData = buffer.getvalue()

        with self.assertRaises(ImageProcessingError):

            prepareCameraImage(
                pngData,
                self.camera,
                self.imageConfig
            )

    def test_configuration_not_modified(self):

        originalCamera = deepcopy(self.camera)
        originalConfig = deepcopy(self.imageConfig)

        with prepareCameraImage(
            self.jpegData,
            self.camera,
            self.imageConfig
        ):

            pass

        self.assertEqual(
            self.camera, originalCamera
        )

        self.assertEqual(
            self.imageConfig, originalConfig
        )

class TestApplyParkBranding(unittest.TestCase):

    def setUp(self):

        self.imageConfig = deepcopy(
            DEFAULT_IMAGE_PROCESSING_CONFIG
        )

        self.backgroundColor = (120, 160, 200)

        self.sourceImage = Image.new(
            "RGB",
            (1024, 768),
            self.backgroundColor
        )

        self.addCleanup(self.sourceImage.close)

        # Use a portable test font instead of relying
        # on an operating-system-specific font path.

        self.testFont = ImageFont.load_default()

        self.fontPatch = patch(
            "imageProcessor.ImageFont.truetype",
            return_value=self.testFont
        )

        self.mockFont = self.fontPatch.start()
        self.addCleanup(self.fontPatch.stop)

    def test_output_dimensions_preserved(self):

        with applyParkBranding(
            self.sourceImage,
            self.imageConfig
        ) as result:

            self.assertEqual(result.size, (1024, 768))

    def test_output_mode_is_rgb(self):

        with applyParkBranding(
            self.sourceImage,
            self.imageConfig
        ) as result:

            self.assertEqual(result.mode, "RGB")

    def test_branding_returns_independent_image(self):

        with applyParkBranding(
            self.sourceImage,
            self.imageConfig
        ) as result:

            self.assertIsNot(result, self.sourceImage)

    def test_original_image_not_modified(self):

        originalData = self.sourceImage.tobytes()

        with applyParkBranding(
            self.sourceImage,
            self.imageConfig
        ):

            pass

        self.assertEqual(
            self.sourceImage.tobytes(),
            originalData
        )

    def test_transparent_background_banner(self):

        with applyParkBranding(
            self.sourceImage,
            self.imageConfig
        ) as result:

            pixel = result.getpixel((500, 75))

            expectedColor = (60, 80, 100)

            for actual, expected in zip(
                pixel, expectedColor
            ):

                self.assertLessEqual(
                    abs(actual - expected), 1
                )

    def test_pixels_outside_banner_unchanged(self):

        with applyParkBranding(
            self.sourceImage,
            self.imageConfig
        ) as result:

            for position in (
                (611, 40),
                (500, 86),
                (800, 100),
                (512, 384),
                (1000, 750)
            ):

                with self.subTest(position=position):

                    self.assertEqual(
                        result.getpixel(position),
                        self.backgroundColor
                    )

    def test_banner_width(self):

        with applyParkBranding(
            self.sourceImage,
            self.imageConfig
        ) as result:

            self.assertNotEqual(
                result.getpixel((610, 75)),
                self.backgroundColor
            )

            self.assertEqual(
                result.getpixel((611, 75)),
                self.backgroundColor
            )

    def test_disabled_branding_preserves_pixels(self):

        self.imageConfig["watermark"]["enabled"] = False

        with applyParkBranding(
            self.sourceImage,
            self.imageConfig
        ) as result:

            self.assertEqual(
                result.tobytes(),
                self.sourceImage.tobytes()
            )

            self.assertIsNot(
                result, self.sourceImage
            )

        self.mockFont.assert_not_called()

    def test_custom_title_changes_branding(self):

        with applyParkBranding(
            self.sourceImage,
            self.imageConfig
        ) as original:

            self.imageConfig["watermark"]["title"] = (
                "Custom Camera Title"
            )

            with applyParkBranding(
                self.sourceImage,
                self.imageConfig
            ) as modified:

                self.assertNotEqual(
                    original.tobytes(),
                    modified.tobytes()
                )

    def test_custom_subtitle_changes_branding(self):

        with applyParkBranding(
            self.sourceImage,
            self.imageConfig
        ) as original:

            self.imageConfig["watermark"]["subtitle"] = (
                "Custom Camera Subtitle"
            )

            with applyParkBranding(
                self.sourceImage,
                self.imageConfig
            ) as modified:

                self.assertNotEqual(
                    original.tobytes(),
                    modified.tobytes()
                )

    def test_configured_font_and_sizes_used(self):

        self.imageConfig["font_path"] = (
            "/test/custom-font.ttf"
        )

        with applyParkBranding(
            self.sourceImage,
            self.imageConfig
        ):

            pass

        self.assertEqual(self.mockFont.call_count, 2)

        self.mockFont.assert_any_call(
            "/test/custom-font.ttf", 30
        )

        self.mockFont.assert_any_call(
            "/test/custom-font.ttf", 20
        )

    def test_font_loading_failure(self):

        self.mockFont.side_effect = OSError(
            "Unable to load font"
        )

        with self.assertRaises(ImageProcessingError):

            applyParkBranding(
                self.sourceImage,
                self.imageConfig
            )

    def test_configuration_not_modified(self):

        originalConfig = deepcopy(self.imageConfig)

        with applyParkBranding(
            self.sourceImage,
            self.imageConfig
        ):

            pass

        self.assertEqual(
            self.imageConfig,
            originalConfig
        )

class TestFormatWeatherText(unittest.TestCase):

    def setUp(self):

        self.imageConfig = deepcopy(
            DEFAULT_IMAGE_PROCESSING_CONFIG
        )

        self.captureTime = datetime(
            2026, 12, 5, 14, 30
        )

        self.observationTime = datetime(
            2026, 12, 5, 13, 45
        )

        self.weatherData = {
            "status": "fresh",
            "source": "api",
            "timestamp": self.observationTime.timestamp(),
            "temperature": 28,
            "feelsLike": 25,
            "windSpeed": 3.2,
            "windDirection": "NW",
            "precToday": 0.0,
            "uv": None
        }

    def test_fresh_weather_text(self):

        result = formatWeatherText(
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

        expected = (
            "Temp: 28F Wind: 3.2mph NW\n"
            "Today's Prec: 0.0in. Feels Like: 25F\n"
            "Dec-05-2026 14:30"
        )

        self.assertEqual(result, expected)

    def test_stale_weather_text(self):

        self.weatherData["status"] = "stale"
        self.weatherData["source"] = "cache"

        result = formatWeatherText(
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

        expected = (
            "Temp: 28F Wind: 3.2mph NW\n"
            "Weather as of 13:45 (stale)\n"
            "Dec-05-2026 14:30"
        )

        self.assertEqual(result, expected)

    def test_unavailable_weather_text(self):

        result = formatWeatherText(
            unavailableWeather(),
            self.captureTime,
            self.imageConfig
        )

        expected = (
            "Weather temporarily unavailable\n\n"
            "Dec-05-2026 14:30"
        )

        self.assertEqual(result, expected)

    def test_disabled_weather_overlay(self):

        self.imageConfig["weather_overlay"]["enabled"] = False

        result = formatWeatherText(
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

        self.assertEqual(
            result,
            "\n\nDec-05-2026 14:30"
        )

    def test_disabled_overlay_without_weather_data(self):

        self.imageConfig["weather_overlay"]["enabled"] = False

        result = formatWeatherText(
            None,
            self.captureTime,
            self.imageConfig
        )

        self.assertEqual(
            result,
            "\n\nDec-05-2026 14:30"
        )

    def test_capture_timestamp_always_displayed(self):

        for status in ("fresh", "stale", "unavailable"):

            with self.subTest(status=status):

                self.weatherData["status"] = status

                result = formatWeatherText(
                    self.weatherData,
                    self.captureTime,
                    self.imageConfig
                )

                self.assertTrue(
                    result.endswith("Dec-05-2026 14:30")
                )

    def test_three_line_layout_preserved(self):

        for status in ("fresh", "stale", "unavailable"):

            with self.subTest(status=status):

                self.weatherData["status"] = status

                result = formatWeatherText(
                    self.weatherData,
                    self.captureTime,
                    self.imageConfig
                )

                self.assertEqual(
                    len(result.split("\n")), 3
                )

    def test_negative_temperatures(self):

        self.weatherData["temperature"] = -15
        self.weatherData["feelsLike"] = -30

        result = formatWeatherText(
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

        self.assertIn("Temp: -15F", result)
        self.assertIn("Feels Like: -30F", result)

    def test_zero_weather_measurements(self):

        self.weatherData.update({
            "temperature": 0,
            "feelsLike": 0,
            "windSpeed": 0.0,
            "precToday": 0.0
        })

        result = formatWeatherText(
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

        self.assertIn("Temp: 0F", result)
        self.assertIn("Wind: 0.0mph", result)
        self.assertIn("Today's Prec: 0.0in.", result)
        self.assertIn("Feels Like: 0F", result)

    def test_high_wind_and_precipitation(self):

        self.weatherData["windSpeed"] = 65.5
        self.weatherData["windDirection"] = "NNW"
        self.weatherData["precToday"] = 3.7

        result = formatWeatherText(
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

        self.assertIn("Wind: 65.5mph NNW", result)
        self.assertIn("Today's Prec: 3.7in.", result)

    def test_midnight_timestamp(self):

        captureTime = datetime(
            2027, 1, 1, 0, 0
        )

        result = formatWeatherText(
            self.weatherData,
            captureTime,
            self.imageConfig
        )

        self.assertTrue(
            result.endswith("Jan-01-2027 00:00")
        )

    def test_stale_observation_and_capture_times_differ(self):

        self.weatherData["status"] = "stale"

        result = formatWeatherText(
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

        self.assertIn(
            "Weather as of 13:45 (stale)",
            result
        )

        self.assertTrue(
            result.endswith("Dec-05-2026 14:30")
        )

    def test_weather_data_not_modified(self):

        originalWeather = deepcopy(self.weatherData)

        formatWeatherText(
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

        self.assertEqual(
            self.weatherData,
            originalWeather
        )

    def test_configuration_not_modified(self):

        originalConfig = deepcopy(self.imageConfig)

        formatWeatherText(
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

        self.assertEqual(
            self.imageConfig,
            originalConfig
        )

class TestApplyWeatherOverlay(unittest.TestCase):

    def setUp(self):

        self.imageConfig = deepcopy(
            DEFAULT_IMAGE_PROCESSING_CONFIG
        )

        self.backgroundColor = (120, 160, 200)

        self.sourceImage = Image.new(
            "RGB",
            (1024, 768),
            self.backgroundColor
        )

        self.addCleanup(self.sourceImage.close)

        self.captureTime = datetime(
            2026, 12, 5, 14, 30
        )

        self.weatherData = {
            "status": "fresh",
            "source": "api",
            "timestamp": self.captureTime.timestamp(),
            "temperature": 28,
            "feelsLike": 25,
            "windSpeed": 3.2,
            "windDirection": "NW",
            "precToday": 0.0,
            "uv": None
        }

        self.testFont = ImageFont.load_default()

        self.fontPatch = patch(
            "imageProcessor.ImageFont.truetype",
            return_value=self.testFont
        )

        self.mockFont = self.fontPatch.start()
        self.addCleanup(self.fontPatch.stop)

    def renderOverlay(self):

        return applyWeatherOverlay(
            self.sourceImage,
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

    def test_output_dimensions_preserved(self):

        with self.renderOverlay() as result:

            self.assertEqual(result.size, (1024, 768))

    def test_output_mode_is_rgb(self):

        with self.renderOverlay() as result:

            self.assertEqual(result.mode, "RGB")

    def test_returns_independent_image(self):

        with self.renderOverlay() as result:

            self.assertIsNot(result, self.sourceImage)

    def test_original_image_not_modified(self):

        originalData = self.sourceImage.tobytes()

        with self.renderOverlay():

            pass

        self.assertEqual(
            self.sourceImage.tobytes(),
            originalData
        )

    def test_transparent_white_background(self):

        with self.renderOverlay() as result:

            pixel = result.getpixel((390, 750))

            expectedColor = (188, 208, 228)

            for actual, expected in zip(
                pixel, expectedColor
            ):

                self.assertLessEqual(
                    abs(actual - expected), 1
                )

    def test_pixels_outside_banner_unchanged(self):

        with self.renderOverlay() as result:

            for position in (
                (0, 689),
                (390, 689),
                (401, 700),
                (500, 750),
                (512, 384),
                (1000, 767)
            ):

                with self.subTest(position=position):

                    self.assertEqual(
                        result.getpixel(position),
                        self.backgroundColor
                    )

    def test_banner_top_boundary(self):

        with self.renderOverlay() as result:

            self.assertEqual(
                result.getpixel((390, 689)),
                self.backgroundColor
            )

            self.assertNotEqual(
                result.getpixel((390, 690)),
                self.backgroundColor
            )

    def test_banner_right_boundary(self):

        with self.renderOverlay() as result:

            self.assertNotEqual(
                result.getpixel((400, 750)),
                self.backgroundColor
            )

            self.assertEqual(
                result.getpixel((401, 750)),
                self.backgroundColor
            )

    def test_banner_extends_to_bottom(self):

        with self.renderOverlay() as result:

            self.assertNotEqual(
                result.getpixel((390, 767)),
                self.backgroundColor
            )

    def test_fresh_weather_text_rendered(self):

        with patch(
            "imageProcessor.ImageDraw.ImageDraw.multiline_text"
        ) as mockText:

            with self.renderOverlay():

                pass

        mockText.assert_called_once()

        args = mockText.call_args.args

        self.assertEqual(args[0], (10, 690))

        self.assertIn(
            "Temp: 28F Wind: 3.2mph NW",
            args[1]
        )

        self.assertIn(
            "Dec-05-2026 14:30",
            args[1]
        )

    def test_stale_weather_text_rendered(self):

        self.weatherData["status"] = "stale"
        self.weatherData["source"] = "cache"

        with patch(
            "imageProcessor.ImageDraw.ImageDraw.multiline_text"
        ) as mockText:

            with self.renderOverlay():

                pass

        mockText.assert_called_once()

        self.assertIn(
            "(stale)",
            mockText.call_args.args[1]
        )

    def test_unavailable_weather_text_rendered(self):

        self.weatherData = unavailableWeather()

        with patch(
            "imageProcessor.ImageDraw.ImageDraw.multiline_text"
        ) as mockText:

            with self.renderOverlay():

                pass

        mockText.assert_called_once()

        self.assertIn(
            "Weather temporarily unavailable",
            mockText.call_args.args[1]
        )

    def test_disabled_weather_renders_timestamp_only(self):

        self.imageConfig["weather_overlay"]["enabled"] = False

        self.weatherData = None

        with patch(
            "imageProcessor.ImageDraw.ImageDraw.multiline_text"
        ) as mockText:

            with self.renderOverlay():

                pass

        mockText.assert_called_once()

        self.assertEqual(
            mockText.call_args.args[1],
            "\n\nDec-05-2026 14:30"
        )

    def test_configured_font_and_size_used(self):

        self.imageConfig["font_path"] = (
            "/test/custom-font.ttf"
        )

        with self.renderOverlay():

            pass

        self.mockFont.assert_called_once_with(
            "/test/custom-font.ttf", 20
        )

    def test_text_rendering_parameters(self):

        with patch(
            "imageProcessor.ImageDraw.ImageDraw.multiline_text"
        ) as mockText:

            with self.renderOverlay():

                pass

        arguments = mockText.call_args.kwargs

        self.assertEqual(
            arguments["fill"], (0, 0, 0)
        )

        self.assertEqual(
            arguments["spacing"], 4
        )

        self.assertIs(
            arguments["font"], self.testFont
        )

    def test_font_loading_failure(self):

        self.mockFont.side_effect = OSError(
            "Unable to load font"
        )

        with self.assertRaises(ImageProcessingError):

            self.renderOverlay()

    def test_text_rendering_failure(self):

        with patch(
            "imageProcessor.ImageDraw.ImageDraw.multiline_text",
            side_effect=ValueError("Rendering failed")
        ):

            with self.assertRaises(ImageProcessingError):

                self.renderOverlay()

    def test_invalid_weather_data_rejected(self):

        self.weatherData = {}

        with self.assertRaises(ImageProcessingError):

            self.renderOverlay()

    def test_weather_data_not_modified(self):

        originalWeather = deepcopy(self.weatherData)

        with self.renderOverlay():

            pass

        self.assertEqual(
            self.weatherData,
            originalWeather
        )

    def test_configuration_not_modified(self):

        originalConfig = deepcopy(self.imageConfig)

        with self.renderOverlay():

            pass

        self.assertEqual(
            self.imageConfig,
            originalConfig
        )

class TestEncodeJpeg(unittest.TestCase):

    def setUp(self):

        self.imageConfig = deepcopy(
            DEFAULT_IMAGE_PROCESSING_CONFIG
        )

        self.sourceImage = Image.new(
            "RGB", (1024, 768), (120, 160, 200)
        )

        self.addCleanup(self.sourceImage.close)

        draw = ImageDraw.Draw(self.sourceImage)

        # Add detail to make JPEG quality comparisons
        # more meaningful.

        for x in range(0, 1024, 16):

            for y in range(0, 768, 16):

                color = (
                    (x * 7 + y * 3) % 256,
                    (x * 3 + y * 11) % 256,
                    (x * 13 + y * 5) % 256
                )

                draw.rectangle(
                    (x, y, x + 15, y + 15),
                    fill=color
                )

    def test_returns_bytes(self):

        result = encodeJpeg(
            self.sourceImage,
            self.imageConfig
        )

        self.assertIsInstance(result, bytes)
        self.assertGreater(len(result), 0)

    def test_valid_jpeg_signature(self):

        result = encodeJpeg(
            self.sourceImage,
            self.imageConfig
        )

        self.assertTrue(
            result.startswith(b"\xff\xd8\xff")
        )

    def test_valid_jpeg_end_marker(self):

        result = encodeJpeg(
            self.sourceImage,
            self.imageConfig
        )

        self.assertTrue(
            result.endswith(b"\xff\xd9")
        )

    def test_jpeg_integrity(self):

        result = encodeJpeg(
            self.sourceImage,
            self.imageConfig
        )

        with Image.open(BytesIO(result)) as image:

            image.verify()

    def test_complete_jpeg_decoding(self):

        result = encodeJpeg(
            self.sourceImage,
            self.imageConfig
        )

        with Image.open(BytesIO(result)) as image:

            image.load()

            self.assertEqual(image.format, "JPEG")

    def test_output_dimensions_preserved(self):

        result = encodeJpeg(
            self.sourceImage,
            self.imageConfig
        )

        with Image.open(BytesIO(result)) as image:

            self.assertEqual(
                image.size, (1024, 768)
            )

    def test_output_mode_is_rgb(self):

        result = encodeJpeg(
            self.sourceImage,
            self.imageConfig
        )

        with Image.open(BytesIO(result)) as image:

            self.assertEqual(image.mode, "RGB")

    def test_rgba_input_converted_to_rgb(self):

        with self.sourceImage.convert("RGBA") as source:

            result = encodeJpeg(
                source,
                self.imageConfig
            )

        with Image.open(BytesIO(result)) as image:

            image.load()

            self.assertEqual(image.mode, "RGB")

    def test_grayscale_input_converted_to_rgb(self):

        with self.sourceImage.convert("L") as source:

            result = encodeJpeg(
                source,
                self.imageConfig
            )

        with Image.open(BytesIO(result)) as image:

            image.load()

            self.assertEqual(image.mode, "RGB")

    def test_custom_image_dimensions_preserved(self):

        with Image.new(
            "RGB", (800, 600), "green"
        ) as source:

            result = encodeJpeg(
                source,
                self.imageConfig
            )

        with Image.open(BytesIO(result)) as image:

            self.assertEqual(image.size, (800, 600))

    def test_configured_jpeg_quality_used(self):

        self.imageConfig["jpeg_quality"] = 85

        with patch.object(
            Image.Image,
            "save",
            autospec=True
        ) as mockSave:

            def simulatedSave(image, buffer, **kwargs):

                buffer.write(b"\xff\xd8\xff\xd9")

            mockSave.side_effect = simulatedSave

            encodeJpeg(
                self.sourceImage,
                self.imageConfig
            )

        mockSave.assert_called_once()

        arguments = mockSave.call_args.kwargs

        self.assertEqual(arguments["format"], "JPEG")
        self.assertEqual(arguments["quality"], 85)

    def test_lower_quality_reduces_file_size(self):

        self.imageConfig["jpeg_quality"] = 95

        highQuality = encodeJpeg(
            self.sourceImage,
            self.imageConfig
        )

        self.imageConfig["jpeg_quality"] = 50

        lowQuality = encodeJpeg(
            self.sourceImage,
            self.imageConfig
        )

        self.assertLess(
            len(lowQuality),
            len(highQuality)
        )

    def test_original_image_not_modified(self):

        originalData = self.sourceImage.tobytes()

        encodeJpeg(
            self.sourceImage,
            self.imageConfig
        )

        self.assertEqual(
            self.sourceImage.tobytes(),
            originalData
        )

    def test_configuration_not_modified(self):

        originalConfig = deepcopy(self.imageConfig)

        encodeJpeg(
            self.sourceImage,
            self.imageConfig
        )

        self.assertEqual(
            self.imageConfig,
            originalConfig
        )

    def test_encoding_failure(self):

        with patch.object(
            Image.Image,
            "save",
            side_effect=OSError("Encoding failed")
        ):

            with self.assertRaises(ImageProcessingError):

                encodeJpeg(
                    self.sourceImage,
                    self.imageConfig
                )

    def test_invalid_encoded_data_rejected(self):

        with patch.object(
            Image.Image,
            "save",
            return_value=None
        ):

            with self.assertRaises(ImageProcessingError):

                encodeJpeg(
                    self.sourceImage,
                    self.imageConfig
                )

    def test_missing_quality_configuration(self):

        del self.imageConfig["jpeg_quality"]

        with self.assertRaises(ImageProcessingError):

            encodeJpeg(
                self.sourceImage,
                self.imageConfig
            )

    def test_encoding_uses_memory_buffer(self):

        originalSave = Image.Image.save

        destinations = []

        def monitoredSave(image, destination, **kwargs):

            destinations.append(destination)

            return originalSave(
                image,
                destination,
                **kwargs
            )

        with patch.object(
            Image.Image,
            "save",
            monitoredSave
        ):

            result = encodeJpeg(
                self.sourceImage,
                self.imageConfig
            )

        self.assertEqual(len(destinations), 1)

        self.assertIsInstance(
            destinations[0], BytesIO
        )

        self.assertTrue(destinations[0].closed)

        self.assertIsInstance(result, bytes)

class TestProcessCameraImage(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        with BytesIO() as buffer:

            with Image.new(
                "RGB", (1920, 1080), (120, 160, 200)
            ) as source:

                draw = ImageDraw.Draw(source)

                draw.rectangle(
                    (0, 700, 1919, 1079),
                    fill=(80, 130, 60)
                )

                source.save(
                    buffer,
                    format="JPEG",
                    quality=95
                )

            cls.jpegData = buffer.getvalue()

    def setUp(self):

        self.imageConfig = deepcopy(
            DEFAULT_IMAGE_PROCESSING_CONFIG
        )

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

        self.captureTime = datetime(
            2026, 12, 5, 14, 30
        )

        self.weatherData = {
            "status": "fresh",
            "source": "api",
            "timestamp": self.captureTime.timestamp(),
            "temperature": 28,
            "feelsLike": 25,
            "windSpeed": 3.2,
            "windDirection": "NW",
            "precToday": 0.0,
            "uv": None
        }

        self.testFont = ImageFont.load_default()

        self.fontPatch = patch(
            "imageProcessor.ImageFont.truetype",
            return_value=self.testFont
        )

        self.mockFont = self.fontPatch.start()
        self.addCleanup(self.fontPatch.stop)

    def runPipeline(self):

        return processCameraImage(
            self.jpegData,
            self.camera,
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

    def assertValidJpeg(
        self, imageData, expectedSize=(1024, 768)
    ):

        self.assertIsInstance(imageData, bytes)

        self.assertTrue(
            imageData.startswith(b"\xff\xd8\xff")
        )

        self.assertTrue(
            imageData.endswith(b"\xff\xd9")
        )

        with Image.open(BytesIO(imageData)) as image:

            image.verify()

        with Image.open(BytesIO(imageData)) as image:

            image.load()

            self.assertEqual(image.format, "JPEG")
            self.assertEqual(image.mode, "RGB")
            self.assertEqual(image.size, expectedSize)

    def test_complete_pipeline(self):

        result = self.runPipeline()

        self.assertValidJpeg(result)

    def test_fresh_weather_pipeline(self):

        self.weatherData["status"] = "fresh"

        result = self.runPipeline()

        self.assertValidJpeg(result)

    def test_stale_weather_pipeline(self):

        self.weatherData["status"] = "stale"
        self.weatherData["source"] = "cache"

        result = self.runPipeline()

        self.assertValidJpeg(result)

    def test_unavailable_weather_pipeline(self):

        self.weatherData = unavailableWeather()

        result = self.runPipeline()

        self.assertValidJpeg(result)

    def test_disabled_weather_pipeline(self):

        self.imageConfig["weather_overlay"]["enabled"] = False
        self.weatherData = None

        result = self.runPipeline()

        self.assertValidJpeg(result)

    def test_disabled_branding_pipeline(self):

        self.imageConfig["watermark"]["enabled"] = False

        result = self.runPipeline()

        self.assertValidJpeg(result)

    def test_both_overlays_disabled(self):

        self.imageConfig["watermark"]["enabled"] = False
        self.imageConfig["weather_overlay"]["enabled"] = False

        self.weatherData = None

        result = self.runPipeline()

        self.assertValidJpeg(result)

        # The capture timestamp still requires a font.

        self.mockFont.assert_called_once_with(
            self.imageConfig["font_path"], 20
        )

    def test_camera_specific_crop(self):

        self.camera["image"]["crop"] = [
            0, 700, 1920, 1080
        ]

        result = self.runPipeline()

        self.assertValidJpeg(result)

        with Image.open(BytesIO(result)) as image:

            pixel = image.getpixel((512, 384))

            expectedColor = (80, 130, 60)

            for actual, expected in zip(
                pixel, expectedColor
            ):

                self.assertLessEqual(
                    abs(actual - expected), 15
                )

    def test_alternate_camera_resolution(self):

        self.camera["image"] = {
            "sourceWidth": 3840,
            "sourceHeight": 2160,
            "crop": [384, 216, 3456, 1944]
        }

        with BytesIO() as buffer:

            with Image.new(
                "RGB", (3840, 2160), "green"
            ) as source:

                source.save(buffer, format="JPEG")

            self.jpegData = buffer.getvalue()

        result = self.runPipeline()

        self.assertValidJpeg(result)

    def test_custom_jpeg_quality(self):

        self.imageConfig["jpeg_quality"] = 75

        result = self.runPipeline()

        self.assertValidJpeg(result)

    def test_branding_changes_final_image(self):

        branded = self.runPipeline()

        self.imageConfig["watermark"]["enabled"] = False

        unbranded = self.runPipeline()

        self.assertNotEqual(branded, unbranded)

    def test_weather_changes_final_image(self):

        fresh = self.runPipeline()

        self.weatherData = unavailableWeather()

        unavailable = self.runPipeline()

        self.assertNotEqual(fresh, unavailable)

    def test_capture_timestamp_changes_final_image(self):

        first = self.runPipeline()

        self.captureTime = datetime(
            2026, 12, 5, 14, 35
        )

        second = self.runPipeline()

        self.assertNotEqual(first, second)

    def test_repeated_processing_is_consistent(self):

        first = self.runPipeline()
        second = self.runPipeline()

        self.assertEqual(first, second)

    def test_camera_configuration_not_modified(self):

        originalCamera = deepcopy(self.camera)

        self.runPipeline()

        self.assertEqual(
            self.camera,
            originalCamera
        )

    def test_image_configuration_not_modified(self):

        originalConfig = deepcopy(self.imageConfig)

        self.runPipeline()

        self.assertEqual(
            self.imageConfig,
            originalConfig
        )

    def test_weather_data_not_modified(self):

        originalWeather = deepcopy(self.weatherData)

        self.runPipeline()

        self.assertEqual(
            self.weatherData,
            originalWeather
        )

    def test_only_one_jpeg_encoding(self):

        originalSave = Image.Image.save

        destinations = []

        def monitoredSave(image, destination, **kwargs):

            destinations.append(destination)

            return originalSave(
                image,
                destination,
                **kwargs
            )

        with patch.object(
            Image.Image,
            "save",
            monitoredSave
        ):

            result = self.runPipeline()

        self.assertEqual(len(destinations), 1)

        self.assertIsInstance(
            destinations[0], BytesIO
        )

        self.assertTrue(destinations[0].closed)

        self.assertValidJpeg(result)

class TestImagePipelineResources(unittest.TestCase):

    def setUp(self):

        self.imageConfig = deepcopy(
            DEFAULT_IMAGE_PROCESSING_CONFIG
        )

        self.camera = {
            "name": "testCamera"
        }

        self.weatherData = unavailableWeather()

        self.captureTime = datetime(
            2026, 12, 5, 14, 30
        )

        self.jpegData = b"synthetic source data"
        self.finalData = b"synthetic final data"

        self.preparedImage = Image.new(
            "RGB", (1024, 768)
        )

        self.brandedImage = Image.new(
            "RGB", (1024, 768)
        )

        self.finalImage = Image.new(
            "RGB", (1024, 768)
        )

        for image in (
            self.preparedImage,
            self.brandedImage,
            self.finalImage
        ):

            self.addCleanup(image.close)

        self.mockPrepare = self.startPatch(
            "imageProcessor.prepareCameraImage",
            return_value=self.preparedImage
        )

        self.mockBranding = self.startPatch(
            "imageProcessor.applyParkBranding",
            return_value=self.brandedImage
        )

        self.mockWeather = self.startPatch(
            "imageProcessor.applyWeatherOverlay",
            return_value=self.finalImage
        )

        self.mockEncode = self.startPatch(
            "imageProcessor.encodeJpeg",
            return_value=self.finalData
        )

    def startPatch(self, target, **kwargs):

        patcher = patch(target, **kwargs)

        result = patcher.start()

        self.addCleanup(patcher.stop)

        return result

    def runPipeline(self):

        return processCameraImage(
            self.jpegData,
            self.camera,
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

    def assertImageClosed(self, image):

        with self.assertRaises(ValueError):

            image.getpixel((0, 0))

    def test_successful_pipeline_returns_encoded_data(self):

        result = self.runPipeline()

        self.assertEqual(result, self.finalData)

    def test_successful_pipeline_closes_all_images(self):

        self.runPipeline()

        self.assertImageClosed(self.preparedImage)
        self.assertImageClosed(self.brandedImage)
        self.assertImageClosed(self.finalImage)

    def test_processing_stage_order(self):

        stages = Mock()

        stages.attach_mock(
            self.mockPrepare, "prepare"
        )

        stages.attach_mock(
            self.mockBranding, "branding"
        )

        stages.attach_mock(
            self.mockWeather, "weather"
        )

        stages.attach_mock(
            self.mockEncode, "encode"
        )

        self.runPipeline()

        self.assertEqual(
            [entry[0] for entry in stages.mock_calls],
            ["prepare", "branding", "weather", "encode"]
        )

    def test_correct_arguments_passed_to_stages(self):

        self.runPipeline()

        self.mockPrepare.assert_called_once_with(
            self.jpegData,
            self.camera,
            self.imageConfig
        )

        self.mockBranding.assert_called_once_with(
            self.preparedImage,
            self.imageConfig
        )

        self.mockWeather.assert_called_once_with(
            self.brandedImage,
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

        self.mockEncode.assert_called_once_with(
            self.finalImage,
            self.imageConfig
        )

    def test_preparation_failure_stops_pipeline(self):

        self.mockPrepare.side_effect = (
            ImageProcessingError("Preparation failed")
        )

        with self.assertRaises(ImageProcessingError):

            self.runPipeline()

        self.mockBranding.assert_not_called()
        self.mockWeather.assert_not_called()
        self.mockEncode.assert_not_called()

    def test_branding_failure_closes_prepared_image(self):

        self.mockBranding.side_effect = (
            ImageProcessingError("Branding failed")
        )

        with self.assertRaises(ImageProcessingError):

            self.runPipeline()

        self.assertImageClosed(self.preparedImage)

        self.mockWeather.assert_not_called()
        self.mockEncode.assert_not_called()

    def test_weather_failure_closes_previous_images(self):

        self.mockWeather.side_effect = (
            ImageProcessingError("Weather overlay failed")
        )

        with self.assertRaises(ImageProcessingError):

            self.runPipeline()

        self.assertImageClosed(self.preparedImage)
        self.assertImageClosed(self.brandedImage)

        self.mockEncode.assert_not_called()

    def test_encoding_failure_closes_all_images(self):

        self.mockEncode.side_effect = (
            ImageProcessingError("Encoding failed")
        )

        with self.assertRaises(ImageProcessingError):

            self.runPipeline()

        self.assertImageClosed(self.preparedImage)
        self.assertImageClosed(self.brandedImage)
        self.assertImageClosed(self.finalImage)

    def test_original_exception_propagated(self):

        originalError = ImageProcessingError(
            "Simulated processing failure"
        )

        self.mockWeather.side_effect = originalError

        with self.assertRaises(
            ImageProcessingError
        ) as context:

            self.runPipeline()

        self.assertIs(
            context.exception,
            originalError
        )

    def test_unexpected_exception_closes_images(self):

        self.mockEncode.side_effect = RuntimeError(
            "Unexpected failure"
        )

        with self.assertRaises(RuntimeError):

            self.runPipeline()

        self.assertImageClosed(self.preparedImage)
        self.assertImageClosed(self.brandedImage)
        self.assertImageClosed(self.finalImage)

class TestImagePipelineIsolation(unittest.TestCase):

    def setUp(self):

        self.imageConfig = deepcopy(
            DEFAULT_IMAGE_PROCESSING_CONFIG
        )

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

        self.weatherData = unavailableWeather()

        self.captureTime = datetime(
            2026, 12, 5, 14, 30
        )

        with BytesIO() as buffer:

            with Image.new(
                "RGB", (1920, 1080), "green"
            ) as source:

                source.save(buffer, format="JPEG")

            self.jpegData = buffer.getvalue()

        self.testFont = ImageFont.load_default()

        fontPatch = patch(
            "imageProcessor.ImageFont.truetype",
            return_value=self.testFont
        )

        fontPatch.start()

        self.addCleanup(fontPatch.stop)

    def runPipeline(self):

        return processCameraImage(
            self.jpegData,
            self.camera,
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

    def test_pipeline_creates_no_working_directory_files(self):

        originalDirectory = os.getcwd()

        with TemporaryDirectory() as directory:

            try:

                os.chdir(directory)

                before = list(
                    Path(directory).rglob("*")
                )

                result = self.runPipeline()

                after = list(
                    Path(directory).rglob("*")
                )

                self.assertEqual(before, after)
                self.assertIsInstance(result, bytes)

            finally:

                os.chdir(originalDirectory)

    def test_pipeline_does_not_make_network_requests(self):

        with patch(
            "requests.sessions.Session.request",
            side_effect=AssertionError(
                "Unexpected HTTP request"
            )
        ) as mockRequest:

            with patch(
                "socket.socket.connect",
                side_effect=AssertionError(
                    "Unexpected network connection"
                )
            ) as mockConnect:

                result = self.runPipeline()

        mockRequest.assert_not_called()
        mockConnect.assert_not_called()

        self.assertIsInstance(result, bytes)

    def test_failed_pipeline_creates_no_working_directory_files(self):

        originalDirectory = os.getcwd()

        self.jpegData = b"invalid image"

        with TemporaryDirectory() as directory:

            try:

                os.chdir(directory)

                with self.assertRaises(ImageProcessingError):

                    self.runPipeline()

                self.assertEqual(
                    list(Path(directory).rglob("*")),
                    []
                )

            finally:

                os.chdir(originalDirectory)

class TestImageResourceOwnership(unittest.TestCase):

    def setUp(self):

        self.image = Image.new(
            "RGB",
            (1024, 768),
            (120, 160, 200)
        )

        self.addCleanup(self.image.close)

        self.imageConfig = deepcopy(
            DEFAULT_IMAGE_PROCESSING_CONFIG
        )

    def assertImageClosed(self, image):

        with self.assertRaises(ValueError):

            image.getpixel((0, 0))

    def assertImageOpen(self, image):

        self.assertIsNotNone(
            image.getpixel((0, 0))
        )

    def test_encoder_closes_temporary_image(self):

        temporaryImage = self.image.copy()

        self.addCleanup(temporaryImage.close)

        with patch.object(
            self.image,
            "convert",
            return_value=temporaryImage
        ):

            result = encodeJpeg(
                self.image,
                self.imageConfig
            )

        self.assertTrue(
            result.startswith(b"\xff\xd8\xff")
        )

        self.assertImageClosed(temporaryImage)
        self.assertImageOpen(self.image)

    def test_encoder_closes_image_on_failure(self):

        temporaryImage = self.image.copy()

        self.addCleanup(temporaryImage.close)

        with patch.object(
            self.image,
            "convert",
            return_value=temporaryImage
        ):

            with patch.object(
                temporaryImage,
                "save",
                side_effect=OSError("Simulated failure")
            ):

                with self.assertRaises(
                    ImageProcessingError
                ):

                    encodeJpeg(
                        self.image,
                        self.imageConfig
                    )

        self.assertImageClosed(temporaryImage)
        self.assertImageOpen(self.image)

    def test_disabled_branding_preserves_input(self):

        self.imageConfig["watermark"]["enabled"] = False

        result = applyParkBranding(
            self.image,
            self.imageConfig
        )

        self.addCleanup(result.close)

        self.assertIsNot(result, self.image)

        result.close()

        self.assertImageClosed(result)
        self.assertImageOpen(self.image)

    def test_encoder_preserves_caller_image(self):

        originalPixels = self.image.tobytes()

        encodeJpeg(
            self.image,
            self.imageConfig
        )

        self.assertImageOpen(self.image)

        self.assertEqual(
            self.image.tobytes(),
            originalPixels
        )

class TestBrandingResourceCleanup(unittest.TestCase):

    def setUp(self):

        self.image = Image.new(
            "RGB",
            (1024, 768),
            (120, 160, 200)
        )

        self.imageConfig = deepcopy(
            DEFAULT_IMAGE_PROCESSING_CONFIG
        )

        self.baseImage = self.image.convert("RGBA")

        self.overlay = Image.new(
            "RGBA",
            self.image.size,
            (0, 0, 0, 0)
        )

        self.composite = self.baseImage.copy()

        self.result = self.composite.convert("RGB")

        self.font = ImageFont.load_default()

        for image in (
            self.image,
            self.baseImage,
            self.overlay,
            self.composite,
            self.result
        ):

            self.addCleanup(image.close)

        self.startPatch(
            patch.object(
                self.image,
                "convert",
                return_value=self.baseImage
            )
        )

        self.startPatch(
            patch(
                "imageProcessor.Image.new",
                return_value=self.overlay
            )
        )

        self.startPatch(
            patch(
                "imageProcessor.Image.alpha_composite",
                return_value=self.composite
            )
        )

        self.startPatch(
            patch.object(
                self.composite,
                "convert",
                return_value=self.result
            )
        )

    def startPatch(self, patcher):

        mock = patcher.start()

        self.addCleanup(patcher.stop)

        return mock

    def assertImageClosed(self, image):

        with self.assertRaises(ValueError):

            image.getpixel((0, 0))

    def assertTemporaryImagesClosed(self):

        for image in (
            self.baseImage,
            self.overlay,
            self.composite
        ):

            self.assertImageClosed(image)

    def test_success_closes_temporary_images(self):

        with patch(
            "imageProcessor.ImageFont.truetype",
            return_value=self.font
        ):

            result = applyParkBranding(
                self.image,
                self.imageConfig
            )

        self.assertTemporaryImagesClosed()

        self.assertIs(result, self.result)

        self.assertIsNotNone(
            result.getpixel((0, 0))
        )

        self.assertIsNotNone(
            self.image.getpixel((0, 0))
        )

    def test_font_failure_closes_all_owned_images(self):

        with patch(
            "imageProcessor.ImageFont.truetype",
            side_effect=OSError("Simulated font failure")
        ):

            with self.assertRaises(ImageProcessingError):

                applyParkBranding(
                    self.image,
                    self.imageConfig
                )

        self.assertTemporaryImagesClosed()

        self.assertImageClosed(self.result)

        self.assertIsNotNone(
            self.image.getpixel((0, 0))
        )

    def test_composite_failure_closes_earlier_images(self):

        with patch(
            "imageProcessor.Image.alpha_composite",
            side_effect=ValueError("Simulated composite failure")
        ):

            with self.assertRaises(ImageProcessingError):

                applyParkBranding(
                    self.image,
                    self.imageConfig
                )

        self.assertImageClosed(self.baseImage)
        self.assertImageClosed(self.overlay)

        self.assertIsNotNone(
            self.image.getpixel((0, 0))
        )

    def test_overlay_failure_closes_base_image(self):

        with patch(
            "imageProcessor.Image.new",
            side_effect=OSError("Simulated overlay failure")
        ):

            with self.assertRaises(ImageProcessingError):

                applyParkBranding(
                    self.image,
                    self.imageConfig
                )

        self.assertImageClosed(self.baseImage)

        self.assertIsNotNone(
            self.image.getpixel((0, 0))
        )

class TestWeatherResourceCleanup(unittest.TestCase):

    def setUp(self):

        self.image = Image.new(
            "RGB",
            (1024, 768),
            (120, 160, 200)
        )

        self.imageConfig = deepcopy(
            DEFAULT_IMAGE_PROCESSING_CONFIG
        )

        self.weatherData = unavailableWeather()

        self.captureTime = datetime(
            2026, 12, 6, 9, 0
        )

        self.baseImage = self.image.convert("RGBA")

        self.overlay = Image.new(
            "RGBA",
            self.image.size,
            (0, 0, 0, 0)
        )

        self.composite = self.baseImage.copy()

        self.result = self.composite.convert("RGB")

        self.font = ImageFont.load_default()

        for image in (
            self.image,
            self.baseImage,
            self.overlay,
            self.composite,
            self.result
        ):

            self.addCleanup(image.close)

        self.startPatch(
            patch.object(
                self.image,
                "convert",
                return_value=self.baseImage
            )
        )

        self.startPatch(
            patch(
                "imageProcessor.Image.new",
                return_value=self.overlay
            )
        )

        self.startPatch(
            patch(
                "imageProcessor.Image.alpha_composite",
                return_value=self.composite
            )
        )

        self.startPatch(
            patch.object(
                self.composite,
                "convert",
                return_value=self.result
            )
        )

    def startPatch(self, patcher):

        mock = patcher.start()

        self.addCleanup(patcher.stop)

        return mock

    def assertImageClosed(self, image):

        with self.assertRaises(ValueError):

            image.getpixel((0, 0))

    def assertTemporaryImagesClosed(self):

        for image in (
            self.baseImage,
            self.overlay,
            self.composite
        ):

            self.assertImageClosed(image)

    def renderWeather(self):

        return applyWeatherOverlay(
            self.image,
            self.weatherData,
            self.captureTime,
            self.imageConfig
        )

    def test_success_closes_temporary_images(self):

        with patch(
            "imageProcessor.ImageFont.truetype",
            return_value=self.font
        ):

            result = self.renderWeather()

        self.assertTemporaryImagesClosed()

        self.assertIs(result, self.result)

        self.assertIsNotNone(
            result.getpixel((0, 0))
        )

        self.assertIsNotNone(
            self.image.getpixel((0, 0))
        )

    def test_font_failure_closes_all_owned_images(self):

        with patch(
            "imageProcessor.ImageFont.truetype",
            side_effect=OSError("Simulated font failure")
        ):

            with self.assertRaises(ImageProcessingError):

                self.renderWeather()

        self.assertTemporaryImagesClosed()

        self.assertImageClosed(self.result)

        self.assertIsNotNone(
            self.image.getpixel((0, 0))
        )

    def test_composite_failure_closes_earlier_images(self):

        with patch(
            "imageProcessor.Image.alpha_composite",
            side_effect=ValueError("Simulated composite failure")
        ):

            with self.assertRaises(ImageProcessingError):

                self.renderWeather()

        self.assertImageClosed(self.baseImage)
        self.assertImageClosed(self.overlay)

        self.assertIsNotNone(
            self.image.getpixel((0, 0))
        )

    def test_overlay_failure_closes_base_image(self):

        with patch(
            "imageProcessor.Image.new",
            side_effect=OSError("Simulated overlay failure")
        ):

            with self.assertRaises(ImageProcessingError):

                self.renderWeather()

        self.assertImageClosed(self.baseImage)

        self.assertIsNotNone(
            self.image.getpixel((0, 0))
        )

class TestPreparationResourceCleanup(unittest.TestCase):

    def setUp(self):

        self.imageConfig = deepcopy(
            DEFAULT_IMAGE_PROCESSING_CONFIG
        )

        self.camera = {
            "name": "testCamera",
            "image": {
                "sourceWidth": 1920,
                "sourceHeight": 1080,
                "crop": [192, 108, 1728, 972]
            }
        }

        with BytesIO() as buffer:

            with Image.new(
                "RGB",
                (1920, 1080),
                (120, 160, 200)
            ) as image:

                image.save(buffer, format="JPEG")

            self.imageData = buffer.getvalue()

        self.sourceBuffer = BytesIO(self.imageData)

        self.sourceImage = Image.open(
            self.sourceBuffer
        )

        self.sourceImage.load()

        self.croppedImage = self.sourceImage.crop(
            (192, 108, 1728, 972)
        )

        self.resizedImage = self.croppedImage.resize(
            (1024, 768)
        )

        self.preparedImage = self.resizedImage.convert(
            "RGB"
        )

        self.addCleanup(self.sourceBuffer.close)

        for image in (
            self.sourceImage,
            self.croppedImage,
            self.resizedImage,
            self.preparedImage
        ):

            self.addCleanup(image.close)

        self.startPatch(
            patch(
                "imageProcessor.BytesIO",
                return_value=self.sourceBuffer
            )
        )

        self.startPatch(
            patch(
                "imageProcessor.Image.open",
                return_value=self.sourceImage
            )
        )

        self.startPatch(
            patch.object(
                self.sourceImage,
                "crop",
                return_value=self.croppedImage
            )
        )

        self.startPatch(
            patch.object(
                self.croppedImage,
                "resize",
                return_value=self.resizedImage
            )
        )

        self.startPatch(
            patch.object(
                self.resizedImage,
                "convert",
                return_value=self.preparedImage
            )
        )

    def startPatch(self, patcher):

        mock = patcher.start()

        self.addCleanup(patcher.stop)

        return mock

    def assertImageClosed(self, image):

        with self.assertRaises(ValueError):

            image.getpixel((0, 0))

    def prepareImage(self):

        return prepareCameraImage(
            self.imageData,
            self.camera,
            self.imageConfig
        )

    def test_success_closes_temporary_resources(self):

        result = self.prepareImage()

        self.assertImageClosed(self.sourceImage)
        self.assertImageClosed(self.croppedImage)
        self.assertImageClosed(self.resizedImage)

        self.assertTrue(self.sourceBuffer.closed)

        self.assertIs(result, self.preparedImage)

        self.assertIsNotNone(
            result.getpixel((0, 0))
        )

    def test_open_failure_closes_buffer(self):

        with patch(
            "imageProcessor.Image.open",
            side_effect=OSError("Simulated open failure")
        ):

            with self.assertRaises(ImageProcessingError):

                self.prepareImage()

        self.assertTrue(self.sourceBuffer.closed)

    def test_crop_failure_closes_source(self):

        with patch.object(
            self.sourceImage,
            "crop",
            side_effect=ValueError("Simulated crop failure")
        ):

            with self.assertRaises(ImageProcessingError):

                self.prepareImage()

        self.assertImageClosed(self.sourceImage)

        self.assertTrue(self.sourceBuffer.closed)

    def test_resize_failure_closes_earlier_images(self):

        with patch.object(
            self.croppedImage,
            "resize",
            side_effect=ValueError("Simulated resize failure")
        ):

            with self.assertRaises(ImageProcessingError):

                self.prepareImage()

        self.assertImageClosed(self.sourceImage)
        self.assertImageClosed(self.croppedImage)

        self.assertTrue(self.sourceBuffer.closed)

    def test_conversion_failure_closes_all_images(self):

        with patch.object(
            self.resizedImage,
            "convert",
            side_effect=ValueError("Simulated conversion failure")
        ):

            with self.assertRaises(ImageProcessingError):

                self.prepareImage()

        self.assertImageClosed(self.sourceImage)
        self.assertImageClosed(self.croppedImage)
        self.assertImageClosed(self.resizedImage)

        self.assertTrue(self.sourceBuffer.closed)

    def test_dimension_failure_closes_source(self):

        self.camera["image"]["sourceWidth"] = 3840

        with self.assertRaises(ImageProcessingError):

            self.prepareImage()

        self.assertImageClosed(self.sourceImage)

        self.assertTrue(self.sourceBuffer.closed)

if __name__ == "__main__":
    unittest.main()
