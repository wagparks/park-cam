import io
import unittest

from contextlib import closing
from unittest.mock import patch, MagicMock, call

from PIL import Image

from botocore.exceptions import (
    ReadTimeoutError,
    EndpointConnectionError,
    ClientError,
    NoCredentialsError
)

from publishToAws import (
    publishImageToAws,
    AwsPublishingError
)


class TestGenericAwsPublishing(unittest.TestCase):

    def setUp(self):

        self.config = {
            "environment": "development",
            "aws": {
                "enabled": True,
                "profile": "dogpark-dev",
                "region": "us-east-2",
                "bucket": "whitefish-dog-park-cam-dev",
                "connect_timeout": 5,
                "read_timeout": 15,
                "max_attempts": 3,
                "retry_delay": 2,
                "max_retry_delay": 10
            },
            "image_processing": {
                "output_width": 1024,
                "output_height": 768
            }
        }

        self.camera = {
            "name": "east",
            "enabled": True,
            "awsUploadImageName":
                "images/currentImageEast.jpeg"
        }

        self.currentObject = "images/currentImage.jpeg"
        self.jpegData = self.createJpeg((1024, 768))

        self.client = MagicMock()

        self.sessionPatch = patch(
            "publishToAws.boto3.Session"
        )

        self.mockSession = self.sessionPatch.start()
        self.addCleanup(self.sessionPatch.stop)

        self.mockSession.return_value.client.return_value = (
            self.client
        )

        self.sleepPatch = patch(
            "publishToAws.time.sleep"
        )

        self.mockSleep = self.sleepPatch.start()
        self.addCleanup(self.sleepPatch.stop)

    def createJpeg(self, size):

        with io.BytesIO() as buffer:

            with closing(
                Image.new("RGB", size, "green")
            ) as image:

                image.save(buffer, format="JPEG")

            return buffer.getvalue()

    def publish(self):

        return publishImageToAws(
            self.jpegData,
            self.camera,
            self.config
        )

    def assertRejected(self):

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.mockSession.assert_not_called()
        self.client.put_object.assert_not_called()

    def test_east_camera(self):

        self.assertEqual(
            self.publish(),
            (
                "images/currentImageEast.jpeg",
                self.currentObject
            )
        )

    def test_north_camera(self):

        self.camera["name"] = "north"
        self.camera["awsUploadImageName"] = (
            "images/currentImageNorth.jpeg"
        )

        self.assertEqual(
            self.publish(),
            (
                "images/currentImageNorth.jpeg",
                self.currentObject
            )
        )

    def test_third_camera(self):

        self.camera["name"] = "pond"
        self.camera["awsUploadImageName"] = (
            "images/currentImagePond.jpeg"
        )

        self.assertEqual(
            self.publish(),
            (
                "images/currentImagePond.jpeg",
                self.currentObject
            )
        )

    def test_fourth_camera(self):

        self.camera["name"] = "entrance"
        self.camera["awsUploadImageName"] = (
            "images/currentImageEntrance.jpeg"
        )

        self.assertEqual(
            self.publish(),
            (
                "images/currentImageEntrance.jpeg",
                self.currentObject
            )
        )

    def test_upload_order_and_parameters(self):

        self.publish()

        self.assertEqual(
            self.client.put_object.call_args_list,
            [
                call(
                    Bucket="whitefish-dog-park-cam-dev",
                    Key="images/currentImageEast.jpeg",
                    Body=self.jpegData,
                    ContentType="image/jpeg"
                ),
                call(
                    Bucket="whitefish-dog-park-cam-dev",
                    Key=self.currentObject,
                    Body=self.jpegData,
                    ContentType="image/jpeg"
                )
            ]
        )

    def test_original_jpeg_bytes_preserved(self):

        self.publish()

        for upload in self.client.put_object.call_args_list:

            self.assertIs(
                upload.kwargs["Body"],
                self.jpegData
            )

    def test_no_intermediate_file_read(self):

        with patch(
            "pathlib.Path.read_bytes",
            side_effect=AssertionError(
                "Unexpected filesystem read"
            )
        ) as mockRead:

            with patch(
                "builtins.open",
                side_effect=AssertionError(
                    "Unexpected file open"
                )
            ) as mockOpen:

                self.assertEqual(
                    self.publish(),
                    (
                        self.camera["awsUploadImageName"],
                        self.currentObject
                    )
                )

                mockRead.assert_not_called()
                mockOpen.assert_not_called()

    def test_missing_object_name(self):

        del self.camera["awsUploadImageName"]

        self.assertRejected()

    def test_none_object_name(self):

        self.camera["awsUploadImageName"] = None

        self.assertRejected()

    def test_empty_object_name(self):

        self.camera["awsUploadImageName"] = ""

        self.assertRejected()

    def test_reserved_current_object_name(self):

        self.camera["awsUploadImageName"] = (
            self.currentObject
        )

        self.assertRejected()

    def test_path_traversal_rejected(self):

        self.camera["awsUploadImageName"] = (
            "images/../unexpected.jpeg"
        )

        self.assertRejected()

    def test_wrong_object_prefix(self):

        self.camera["awsUploadImageName"] = (
            "other/currentImageEast.jpeg"
        )

        self.assertRejected()

    def test_wrong_object_extension(self):

        self.camera["awsUploadImageName"] = (
            "images/currentImageEast.png"
        )

        self.assertRejected()

    def test_nested_object_path_rejected(self):

        self.camera["awsUploadImageName"] = (
            "images/other/currentImageEast.jpeg"
        )

        self.assertRejected()

    def test_disabled_camera_rejected(self):

        self.camera["enabled"] = False

        self.assertRejected()

    def test_missing_camera_enabled_defaults_true(self):

        del self.camera["enabled"]

        self.assertEqual(len(self.publish()), 2)

    def test_invalid_camera_enabled_setting(self):

        for value in ("true", 1, None):

            with self.subTest(value=value):

                self.camera["enabled"] = value
                self.assertRejected()

    def test_invalid_camera_configuration(self):

        for value in (None, [], "east", 123):

            with self.subTest(value=value):

                self.camera = value
                self.assertRejected()



    def test_correct_image_dimensions(self):

        self.assertEqual(len(self.publish()), 2)

    def test_incorrect_image_dimensions(self):

        for size in (
            (1920, 1080),
            (3840, 2160),
            (768, 1024),
            (640, 480),
            (1024, 767),
            (1023, 768)
        ):

            with self.subTest(size=size):

                self.jpegData = self.createJpeg(size)
                self.assertRejected()

    def test_alternative_configured_dimensions(self):

        self.config["image_processing"] = {
            "output_width": 800,
            "output_height": 600
        }

        self.jpegData = self.createJpeg((800, 600))

        self.assertEqual(len(self.publish()), 2)

    def test_missing_image_configuration_uses_defaults(self):

        del self.config["image_processing"]

        self.assertEqual(len(self.publish()), 2)

    def test_empty_image_configuration_uses_defaults(self):

        self.config["image_processing"] = {}

        self.assertEqual(len(self.publish()), 2)

    def test_partial_image_configuration(self):

        self.config["image_processing"] = {
            "output_width": 800
        }

        self.jpegData = self.createJpeg((800, 768))

        self.assertEqual(len(self.publish()), 2)

    def test_invalid_image_configuration(self):

        for value in (None, [], "invalid", 123):

            with self.subTest(value=value):

                self.config["image_processing"] = value
                self.assertRejected()

    def test_invalid_configured_width(self):

        for value in (
            0, -1, 4097, 1024.0,
            "1024", True, None
        ):

            with self.subTest(value=value):

                self.config["image_processing"][
                    "output_width"
                ] = value

                self.assertRejected()

    def test_invalid_configured_height(self):

        for value in (
            0, -1, 4097, 768.0,
            "768", False, None
        ):

            with self.subTest(value=value):

                self.config["image_processing"][
                    "output_height"
                ] = value

                self.assertRejected()

    def test_empty_jpeg_data(self):

        self.jpegData = b""

        self.assertRejected()

    def test_invalid_jpeg_data(self):

        self.jpegData = b"Not a JPEG image"

        self.assertRejected()

    def test_truncated_jpeg_data(self):

        self.jpegData = self.jpegData[
            :len(self.jpegData) // 2
        ]

        self.assertRejected()

    def test_invalid_jpeg_data_type(self):

        original = self.jpegData

        for value in (
            None,
            "image.jpeg",
            bytearray(original),
            memoryview(original),
            123
        ):

            with self.subTest(value=type(value).__name__):

                self.jpegData = value
                self.assertRejected()

    def test_png_data_rejected(self):

        with io.BytesIO() as buffer:

            with closing(
                Image.new("RGB", (1024, 768), "green")
            ) as image:

                image.save(buffer, format="PNG")

            self.jpegData = buffer.getvalue()

        self.assertRejected()

    def test_invalid_jpeg_does_not_create_aws_client(self):

        self.jpegData = b"invalid"

        self.assertRejected()
        self.client.close.assert_not_called()



    def test_development_bucket_restriction(self):

        self.config["aws"]["bucket"] = (
            "whitefish-dog-park-cam"
        )

        self.assertRejected()

    def test_development_other_bucket_rejected(self):

        self.config["aws"]["bucket"] = (
            "unexpected-bucket"
        )

        self.assertRejected()

    def test_development_profile_restriction(self):

        self.config["aws"]["profile"] = "default"

        self.assertRejected()

    def test_development_other_profile_rejected(self):

        self.config["aws"]["profile"] = "unexpected"

        self.assertRejected()

    def test_invalid_environment(self):

        for value in (
            "testing",
            "staging",
            "",
            None
        ):

            with self.subTest(value=value):

                self.config["environment"] = value
                self.assertRejected()

    def test_aws_disabled(self):

        self.config["aws"]["enabled"] = False

        self.assertEqual(self.publish(), ())

        self.mockSession.assert_not_called()
        self.client.put_object.assert_not_called()
        self.client.close.assert_not_called()

    def test_aws_disabled_skips_image_validation(self):

        self.config["aws"]["enabled"] = False
        self.jpegData = b"invalid"

        with patch(
            "publishToAws.validateJpegData"
        ) as mockValidate:

            self.assertEqual(self.publish(), ())

            mockValidate.assert_not_called()
            self.mockSession.assert_not_called()

    def test_invalid_aws_enabled_setting(self):

        for value in (
            "true", "false", 1, 0, None
        ):

            with self.subTest(value=value):

                self.config["aws"]["enabled"] = value
                self.assertRejected()

    def test_missing_aws_enabled_setting(self):

        del self.config["aws"]["enabled"]

        self.assertRejected()

    def test_invalid_aws_region(self):

        for value in ("", None, 123):

            with self.subTest(value=value):

                self.config["aws"]["region"] = value
                self.assertRejected()

    def test_invalid_aws_timeout_settings(self):

        for field in (
            "connect_timeout",
            "read_timeout"
        ):

            original = self.config["aws"][field]

            for value in (0, -1, True, "5", None):

                with self.subTest(
                    field=field,
                    value=value
                ):

                    self.config["aws"][field] = value
                    self.assertRejected()

            self.config["aws"][field] = original

    def test_invalid_aws_retry_settings(self):

        for field in (
            "max_attempts",
            "retry_delay",
            "max_retry_delay"
        ):

            original = self.config["aws"][field]

            for value in (0, -1, True, "3", None):

                with self.subTest(
                    field=field,
                    value=value
                ):

                    self.config["aws"][field] = value
                    self.assertRejected()

            self.config["aws"][field] = original

    def test_invalid_retry_delay_relationship(self):

        self.config["aws"]["retry_delay"] = 10
        self.config["aws"]["max_retry_delay"] = 2

        self.assertRejected()

    def test_development_session_configuration(self):

        self.publish()

        self.mockSession.assert_called_once_with(
            profile_name="dogpark-dev",
            region_name="us-east-2"
        )

    def test_development_upload_bucket(self):

        self.publish()

        for upload in self.client.put_object.call_args_list:

            self.assertEqual(
                upload.kwargs["Bucket"],
                "whitefish-dog-park-cam-dev"
            )



    def createTimeout(self):

        return ReadTimeoutError(
            endpoint_url="https://example.invalid"
        )

    def createAwsError(self, code, status):

        return ClientError(
            {
                "Error": {
                    "Code": code,
                    "Message": "Simulated AWS error"
                },
                "ResponseMetadata": {
                    "HTTPStatusCode": status
                }
            },
            "PutObject"
        )

    def test_retry_camera_upload(self):

        self.client.put_object.side_effect = [
            self.createTimeout(),
            {},
            {}
        ]

        self.assertEqual(
            self.publish(),
            (
                self.camera["awsUploadImageName"],
                self.currentObject
            )
        )

        self.assertEqual(
            self.client.put_object.call_count, 3
        )

        self.mockSleep.assert_called_once_with(2)

    def test_retry_current_image_upload(self):

        self.client.put_object.side_effect = [
            {},
            self.createTimeout(),
            {}
        ]

        self.assertEqual(len(self.publish()), 2)

        keys = [
            upload.kwargs["Key"]
            for upload in
            self.client.put_object.call_args_list
        ]

        self.assertEqual(
            keys,
            [
                self.camera["awsUploadImageName"],
                self.currentObject,
                self.currentObject
            ]
        )

    def test_retry_endpoint_connection_error(self):

        self.client.put_object.side_effect = [
            EndpointConnectionError(
                endpoint_url="https://example.invalid"
            ),
            {},
            {}
        ]

        self.assertEqual(len(self.publish()), 2)
        self.mockSleep.assert_called_once_with(2)

    def test_retry_aws_throttling(self):

        self.client.put_object.side_effect = [
            self.createAwsError("SlowDown", 503),
            {},
            {}
        ]

        self.assertEqual(len(self.publish()), 2)
        self.mockSleep.assert_called_once_with(2)

    def test_retry_aws_service_unavailable(self):

        self.client.put_object.side_effect = [
            self.createAwsError(
                "ServiceUnavailable", 503
            ),
            {},
            {}
        ]

        self.assertEqual(len(self.publish()), 2)
        self.mockSleep.assert_called_once_with(2)

    def test_exponential_retry_delays(self):

        self.client.put_object.side_effect = [
            self.createTimeout(),
            self.createTimeout(),
            {},
            {}
        ]

        self.assertEqual(len(self.publish()), 2)

        self.assertEqual(
            self.mockSleep.call_args_list,
            [call(2), call(4)]
        )

    def test_maximum_retry_delay(self):

        self.config["aws"]["max_attempts"] = 5
        self.config["aws"]["retry_delay"] = 2
        self.config["aws"]["max_retry_delay"] = 5

        self.client.put_object.side_effect = [
            self.createTimeout(),
            self.createTimeout(),
            self.createTimeout(),
            self.createTimeout(),
            {},
            {}
        ]

        self.assertEqual(len(self.publish()), 2)

        self.assertEqual(
            self.mockSleep.call_args_list,
            [call(2), call(4), call(5), call(5)]
        )

    def test_camera_upload_retries_exhausted(self):

        self.client.put_object.side_effect = (
            self.createTimeout()
        )

        with self.assertRaises(
            AwsPublishingError
        ) as context:

            self.publish()

        self.assertEqual(
            context.exception.uploadedObjects, ()
        )

        self.assertEqual(
            self.client.put_object.call_count, 3
        )

        for upload in self.client.put_object.call_args_list:

            self.assertEqual(
                upload.kwargs["Key"],
                self.camera["awsUploadImageName"]
            )

        self.assertEqual(
            self.mockSleep.call_args_list,
            [call(2), call(4)]
        )

        self.client.close.assert_called_once()


    def test_partial_upload_failure(self):

        self.client.put_object.side_effect = [
            {},
            self.createTimeout(),
            self.createTimeout(),
            self.createTimeout()
        ]

        with self.assertRaises(
            AwsPublishingError
        ) as context:

            self.publish()

        self.assertEqual(
            context.exception.uploadedObjects,
            (self.camera["awsUploadImageName"],)
        )

        self.assertEqual(
            self.client.put_object.call_count, 4
        )

        uploadedKeys = [
            upload.kwargs["Key"]
            for upload in
            self.client.put_object.call_args_list
        ]

        self.assertEqual(
            uploadedKeys,
            [
                self.camera["awsUploadImageName"],
                self.currentObject,
                self.currentObject,
                self.currentObject
            ]
        )

        self.assertEqual(
            self.mockSleep.call_args_list,
            [call(2), call(4)]
        )

        self.client.close.assert_called_once()


    def test_access_denied_not_retried(self):

        self.client.put_object.side_effect = (
            self.createAwsError("AccessDenied", 403)
        )

        with self.assertRaises(
            AwsPublishingError
        ) as context:

            self.publish()

        self.assertEqual(
            context.exception.uploadedObjects, ()
        )

        self.client.put_object.assert_called_once()
        self.mockSleep.assert_not_called()

    def test_missing_bucket_not_retried(self):

        self.client.put_object.side_effect = (
            self.createAwsError("NoSuchBucket", 404)
        )

        with self.assertRaises(AwsPublishingError):

            self.publish()

        self.client.put_object.assert_called_once()
        self.mockSleep.assert_not_called()

    def test_partial_permanent_failure(self):

        self.client.put_object.side_effect = [
            {},
            self.createAwsError("AccessDenied", 403)
        ]

        with self.assertRaises(
            AwsPublishingError
        ) as context:

            self.publish()

        self.assertEqual(
            context.exception.uploadedObjects,
            (self.camera["awsUploadImageName"],)
        )

        self.assertEqual(
            self.client.put_object.call_count, 2
        )

        self.mockSleep.assert_not_called()

    def test_third_camera_partial_failure(self):

        self.camera["name"] = "pond"
        self.camera["awsUploadImageName"] = (
            "images/currentImagePond.jpeg"
        )

        self.client.put_object.side_effect = [
            {},
            self.createTimeout(),
            self.createTimeout(),
            self.createTimeout()
        ]

        with self.assertRaises(
            AwsPublishingError
        ) as context:

            self.publish()

        self.assertEqual(
            context.exception.uploadedObjects,
            ("images/currentImagePond.jpeg",)
        )

    def test_retry_preserves_original_image_bytes(self):

        self.client.put_object.side_effect = [
            self.createTimeout(),
            {},
            self.createTimeout(),
            {}
        ]

        self.assertEqual(len(self.publish()), 2)

        for upload in self.client.put_object.call_args_list:

            self.assertIs(
                upload.kwargs["Body"],
                self.jpegData
            )



    def test_client_closed_after_success(self):

        self.assertEqual(len(self.publish()), 2)

        self.client.close.assert_called_once()

    def test_client_closed_after_retry_recovery(self):

        self.client.put_object.side_effect = [
            self.createTimeout(),
            {},
            {}
        ]

        self.assertEqual(len(self.publish()), 2)

        self.client.close.assert_called_once()

    def test_client_closed_after_exhausted_retries(self):

        self.client.put_object.side_effect = (
            self.createTimeout()
        )

        with self.assertRaises(AwsPublishingError):

            self.publish()

        self.client.close.assert_called_once()

    def test_client_closed_after_partial_failure(self):

        self.client.put_object.side_effect = [
            {},
            self.createTimeout(),
            self.createTimeout(),
            self.createTimeout()
        ]

        with self.assertRaises(AwsPublishingError):

            self.publish()

        self.client.close.assert_called_once()

    def test_client_closed_after_permanent_failure(self):

        self.client.put_object.side_effect = (
            self.createAwsError("AccessDenied", 403)
        )

        with self.assertRaises(AwsPublishingError):

            self.publish()

        self.client.close.assert_called_once()

    def test_cleanup_failure_preserves_success(self):

        self.client.close.side_effect = RuntimeError(
            "Simulated cleanup failure"
        )

        self.assertEqual(
            self.publish(),
            (
                self.camera["awsUploadImageName"],
                self.currentObject
            )
        )

        self.client.close.assert_called_once()

    def test_cleanup_failure_preserves_upload_failure(self):

        self.client.put_object.side_effect = (
            self.createTimeout()
        )

        self.client.close.side_effect = RuntimeError(
            "Simulated cleanup failure"
        )

        with self.assertRaises(
            AwsPublishingError
        ) as context:

            self.publish()

        self.assertEqual(
            context.exception.uploadedObjects, ()
        )

        self.assertIn(
            "Upload failed",
            str(context.exception)
        )

        self.client.close.assert_called_once()

    def test_cleanup_failure_preserves_partial_result(self):

        self.client.put_object.side_effect = [
            {},
            self.createTimeout(),
            self.createTimeout(),
            self.createTimeout()
        ]

        self.client.close.side_effect = RuntimeError(
            "Simulated cleanup failure"
        )

        with self.assertRaises(
            AwsPublishingError
        ) as context:

            self.publish()

        self.assertEqual(
            context.exception.uploadedObjects,
            (self.camera["awsUploadImageName"],)
        )

        self.assertIn(
            "Upload failed",
            str(context.exception)
        )

        self.client.close.assert_called_once()

    def test_cleanup_failure_after_retry_recovery(self):

        self.client.put_object.side_effect = [
            self.createTimeout(),
            {},
            {}
        ]

        self.client.close.side_effect = RuntimeError(
            "Simulated cleanup failure"
        )

        self.assertEqual(len(self.publish()), 2)

        self.client.close.assert_called_once()

    def test_cleanup_failure_logged_safely(self):

        self.client.close.side_effect = RuntimeError(
            "SENSITIVE_TEST_VALUE"
        )

        with self.assertLogs(level="WARNING") as logs:

            self.assertEqual(len(self.publish()), 2)

        messages = " ".join(logs.output)

        self.assertIn(
            "AWS client cleanup failed",
            messages
        )

        self.assertIn("RuntimeError", messages)

        self.assertNotIn(
            "SENSITIVE_TEST_VALUE",
            messages
        )

    def test_client_not_closed_when_not_created(self):

        self.jpegData = b"invalid"

        self.assertRejected()

        self.client.close.assert_not_called()

    def test_client_closed_after_both_uploads(self):

        self.publish()

        methods = [
            entry[0]
            for entry in self.client.method_calls
        ]

        self.assertEqual(
            methods,
            ["put_object", "put_object", "close"]
        )


    def test_aws_sdk_configuration(self):

        self.publish()

        self.mockSession.assert_called_once_with(
            profile_name="dogpark-dev",
            region_name="us-east-2"
        )

        sdkConfig = (
            self.mockSession.return_value.client
            .call_args.kwargs["config"]
        )

        self.assertEqual(sdkConfig.connect_timeout, 5)
        self.assertEqual(sdkConfig.read_timeout, 15)

        self.assertEqual(
            sdkConfig.retries["total_max_attempts"],
            1
        )

        self.assertEqual(
            sdkConfig.retries["mode"],
            "standard"
        )

    def test_invalid_credentials_not_retried(self):

        self.client.put_object.side_effect = (
            self.createAwsError(
                "InvalidAccessKeyId", 403
            )
        )

        with self.assertRaises(AwsPublishingError) as context:
            self.publish()

        self.assertEqual(
            context.exception.uploadedObjects, ()
        )

        self.client.put_object.assert_called_once()
        self.mockSleep.assert_not_called()
        self.client.close.assert_called_once()

    def test_missing_credentials_not_retried(self):

        self.client.put_object.side_effect = (
            NoCredentialsError()
        )

        with self.assertRaises(AwsPublishingError) as context:
            self.publish()

        self.assertEqual(
            context.exception.uploadedObjects, ()
        )

        self.client.put_object.assert_called_once()
        self.mockSleep.assert_not_called()
        self.client.close.assert_called_once()

    def test_client_initialization_failure(self):

        self.mockSession.side_effect = (
            NoCredentialsError()
        )

        with self.assertRaises(AwsPublishingError) as context:
            self.publish()

        self.assertEqual(
            context.exception.uploadedObjects, ()
        )

        self.mockSession.assert_called_once()
        self.client.put_object.assert_not_called()
        self.mockSleep.assert_not_called()
        self.client.close.assert_not_called()

    def test_retry_aws_internal_error(self):

        self.client.put_object.side_effect = [
            self.createAwsError("InternalError", 500),
            {},
            {}
        ]

        self.assertEqual(
            self.publish(),
            (
                self.camera["awsUploadImageName"],
                self.currentObject
            )
        )

        self.assertEqual(
            self.client.put_object.call_count, 3
        )

        self.mockSleep.assert_called_once_with(2)
        self.client.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
