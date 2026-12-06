import unittest

from copy import deepcopy
from unittest.mock import patch

from publishToAws import (
    publishToAws,
    publishImageToAws,
    AwsPublishingError
)

from imageProcessor import (
    validateOutputDimensions,
    ImageConfigurationError
)


class TestAwsConfiguration(unittest.TestCase):

    def setUp(self):

        self.config = {
            "environment": "development",
            "aws": {
                "enabled": True,
                "profile": "dogpark-dev",
                "region": "us-east-2",
                "bucket": "whitefish-dog-park-cam-dev"
            }
        }

        self.camera = {
            "name": "east",
            "enabled": True,
            "awsUploadImageName":
                "images/currentImageEast.jpeg"
        }

    def publishLegacy(self, config):

        return publishToAws(
            "nonexistent.jpeg",
            self.camera["awsUploadImageName"],
            config
        )

    def publishGeneric(self, config):

        return publishImageToAws(
            b"invalid",
            self.camera,
            config
        )

    def assertRejectedByBothInterfaces(self, config):

        for publish in (
            self.publishLegacy,
            self.publishGeneric
        ):

            with self.subTest(
                interface=publish.__name__
            ):

                with patch(
                    "publishToAws.boto3.Session"
                ) as mockSession:

                    with patch(
                        "publishToAws.readImage"
                    ) as mockRead:

                        with patch(
                            "publishToAws.validateJpegData"
                        ) as mockValidate:

                            with self.assertRaises(
                                AwsPublishingError
                            ):

                                publish(config)

                            mockSession.assert_not_called()
                            mockRead.assert_not_called()
                            mockValidate.assert_not_called()

    def test_invalid_application_configuration(self):

        for value in (
            None, [], "invalid", 42, True
        ):

            with self.subTest(value=value):

                self.assertRejectedByBothInterfaces(
                    value
                )

    def test_missing_aws_configuration(self):

        self.assertRejectedByBothInterfaces({})

    def test_invalid_aws_configuration(self):

        for value in (
            None, [], "invalid", 42, True
        ):

            with self.subTest(value=value):

                self.assertRejectedByBothInterfaces(
                    {"aws": value}
                )

    def test_empty_aws_configuration(self):

        self.assertRejectedByBothInterfaces(
            {"aws": {}}
        )

    def test_missing_aws_enabled(self):

        del self.config["aws"]["enabled"]

        self.assertRejectedByBothInterfaces(
            self.config
        )

    def test_invalid_aws_enabled(self):

        for value in (
            "true", "false", 1, 0, None, [], {}
        ):

            with self.subTest(value=value):

                config = deepcopy(self.config)
                config["aws"]["enabled"] = value

                self.assertRejectedByBothInterfaces(
                    config
                )

    def test_missing_aws_profile(self):

        del self.config["aws"]["profile"]

        self.assertRejectedByBothInterfaces(
            self.config
        )

    def test_missing_aws_bucket(self):

        del self.config["aws"]["bucket"]

        self.assertRejectedByBothInterfaces(
            self.config
        )

    def test_missing_aws_region(self):

        del self.config["aws"]["region"]

        self.assertRejectedByBothInterfaces(
            self.config
        )

    def test_missing_environment(self):

        del self.config["environment"]

        self.assertRejectedByBothInterfaces(
            self.config
        )

    def test_disabled_publishing_skips_validation(self):

        config = {
            "aws": {
                "enabled": False
            }
        }

        for publish in (
            self.publishLegacy,
            self.publishGeneric
        ):

            with self.subTest(
                interface=publish.__name__
            ):

                with patch(
                    "publishToAws.boto3.Session"
                ) as mockSession:

                    with patch(
                        "publishToAws.readImage"
                    ) as mockRead:

                        with patch(
                            "publishToAws.validateJpegData"
                        ) as mockValidate:

                            self.assertEqual(
                                publish(config), ()
                            )

                            mockSession.assert_not_called()
                            mockRead.assert_not_called()
                            mockValidate.assert_not_called()

    def test_development_rejects_production_bucket(self):

        self.config["aws"]["bucket"] = (
            "whitefish-dog-park-cam"
        )

        self.assertRejectedByBothInterfaces(
            self.config
        )

    def test_development_rejects_default_profile(self):

        self.config["aws"]["profile"] = "default"

        self.assertRejectedByBothInterfaces(
            self.config
        )


class TestSharedOutputDimensions(unittest.TestCase):

    def test_default_dimensions(self):

        self.assertEqual(
            validateOutputDimensions({}),
            (1024, 768)
        )

    def test_partial_width_configuration(self):

        self.assertEqual(
            validateOutputDimensions({
                "output_width": 800
            }),
            (800, 768)
        )

    def test_partial_height_configuration(self):

        self.assertEqual(
            validateOutputDimensions({
                "output_height": 600
            }),
            (1024, 600)
        )

    def test_custom_dimensions(self):

        self.assertEqual(
            validateOutputDimensions({
                "output_width": 800,
                "output_height": 600
            }),
            (800, 600)
        )

    def test_minimum_dimensions(self):

        self.assertEqual(
            validateOutputDimensions({
                "output_width": 1,
                "output_height": 1
            }),
            (1, 1)
        )

    def test_maximum_dimensions(self):

        self.assertEqual(
            validateOutputDimensions({
                "output_width": 4096,
                "output_height": 4096
            }),
            (4096, 4096)
        )

    def test_invalid_dimension_values(self):

        for field in (
            "output_width",
            "output_height"
        ):

            for value in (
                None, True, False,
                "1024", 1024.0,
                0, -1, 4097
            ):

                with self.subTest(
                    field=field,
                    value=value
                ):

                    with self.assertRaises(
                        ImageConfigurationError
                    ):

                        validateOutputDimensions({
                            field: value
                        })

    def test_invalid_dimension_configuration(self):

        for value in (
            None, [], "invalid", 42, True
        ):

            with self.subTest(value=value):

                with self.assertRaises(
                    ImageConfigurationError
                ):

                    validateOutputDimensions(value)

    def test_dimension_validation_independent_of_font(self):

        self.assertEqual(
            validateOutputDimensions({
                "font_path": "/nonexistent/font.ttf"
            }),
            (1024, 768)
        )


if __name__ == "__main__":

    unittest.main()
