
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch, MagicMock, call

from PIL import Image

from botocore.exceptions import (
    ClientError,
    ReadTimeoutError,
    EndpointConnectionError,
    NoCredentialsError
)

from publishToAws import (
    publishToAws,
    validateAwsConfig,
    AwsPublishingError
)


class TestAwsPublishing(unittest.TestCase):

    def setUp(self):

        self.tempDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempDirectory.cleanup)

        self.imagePath = (
            Path(self.tempDirectory.name) / "test.jpeg"
        )

        Image.new(
            "RGB",
            (1024, 768),
            color="green"
        ).save(self.imagePath, format="JPEG")

        self.imageData = self.imagePath.read_bytes()

        self.cameraObject = "images/currentImageEast.jpeg"
        self.currentObject = "images/currentImage.jpeg"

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
            }
        }

        self.client = MagicMock()

        self.client.put_object.return_value = {
            "ResponseMetadata": {
                "HTTPStatusCode": 200
            }
        }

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


    def publish(self):

        return publishToAws(
            self.imagePath,
            self.cameraObject,
            self.config
        )


    def awsError(self, code, status):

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


    def timeoutError(self):

        return ReadTimeoutError(
            endpoint_url="https://example.invalid"
        )


    def test_successful_publishing(self):

        result = self.publish()

        self.assertEqual(
            result,
            (self.cameraObject, self.currentObject)
        )

        self.assertEqual(
            self.client.put_object.call_args_list,
            [
                call(
                    Bucket="whitefish-dog-park-cam-dev",
                    Key=self.cameraObject,
                    Body=self.imageData,
                    ContentType="image/jpeg"
                ),
                call(
                    Bucket="whitefish-dog-park-cam-dev",
                    Key=self.currentObject,
                    Body=self.imageData,
                    ContentType="image/jpeg"
                )
            ]
        )

        self.mockSleep.assert_not_called()
        self.client.close.assert_called_once()


    def test_aws_client_configuration(self):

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


    def test_publishing_disabled(self):

        self.config["aws"]["enabled"] = False

        self.assertEqual(self.publish(), ())

        self.mockSession.assert_not_called()
        self.client.put_object.assert_not_called()


    def test_timeout_then_success(self):

        self.client.put_object.side_effect = [
            self.timeoutError(),
            {},
            {}
        ]

        result = self.publish()

        self.assertEqual(len(result), 2)
        self.assertEqual(
            self.client.put_object.call_count, 3
        )

        self.mockSleep.assert_called_once_with(2)


    def test_endpoint_failure_then_success(self):

        self.client.put_object.side_effect = [
            EndpointConnectionError(
                endpoint_url="https://example.invalid"
            ),
            {},
            {}
        ]

        self.assertEqual(len(self.publish()), 2)

        self.mockSleep.assert_called_once_with(2)


    def test_exponential_retry_delay(self):

        self.client.put_object.side_effect = [
            self.timeoutError(),
            self.timeoutError(),
            {},
            {}
        ]

        self.assertEqual(len(self.publish()), 2)

        self.assertEqual(
            self.mockSleep.call_args_list,
            [call(2), call(4)]
        )


    def test_retry_delay_limit(self):

        self.config["aws"]["max_attempts"] = 5
        self.config["aws"]["max_retry_delay"] = 5

        self.client.put_object.side_effect = [
            self.timeoutError(),
            self.timeoutError(),
            self.timeoutError(),
            self.timeoutError(),
            {},
            {}
        ]

        self.assertEqual(len(self.publish()), 2)

        self.assertEqual(
            self.mockSleep.call_args_list,
            [call(2), call(4), call(5), call(5)]
        )


    def test_all_attempts_fail(self):

        self.client.put_object.side_effect = (
            self.timeoutError()
        )

        with self.assertRaises(AwsPublishingError) as error:
            self.publish()

        self.assertEqual(
            error.exception.uploadedObjects, ()
        )

        self.assertEqual(
            self.client.put_object.call_count, 3
        )

        self.assertEqual(
            self.mockSleep.call_args_list,
            [call(2), call(4)]
        )

        for uploadCall in (
            self.client.put_object.call_args_list
        ):
            self.assertEqual(
                uploadCall.kwargs["Key"],
                self.cameraObject
            )

        self.client.close.assert_called_once()


    def test_aws_throttling_then_success(self):

        self.client.put_object.side_effect = [
            self.awsError("SlowDown", 503),
            {},
            {}
        ]

        self.assertEqual(len(self.publish()), 2)

        self.mockSleep.assert_called_once_with(2)


    def test_aws_service_failure_then_success(self):

        self.client.put_object.side_effect = [
            self.awsError("InternalError", 500),
            {},
            {}
        ]

        self.assertEqual(len(self.publish()), 2)

        self.mockSleep.assert_called_once_with(2)


    def test_access_denied_not_retried(self):

        self.client.put_object.side_effect = (
            self.awsError("AccessDenied", 403)
        )

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.assertEqual(
            self.client.put_object.call_count, 1
        )

        self.mockSleep.assert_not_called()
        self.client.close.assert_called_once()


    def test_invalid_credentials_not_retried(self):

        self.client.put_object.side_effect = (
            self.awsError("InvalidAccessKeyId", 403)
        )

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.assertEqual(
            self.client.put_object.call_count, 1
        )

        self.mockSleep.assert_not_called()


    def test_missing_credentials_not_retried(self):

        self.client.put_object.side_effect = (
            NoCredentialsError()
        )

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.assertEqual(
            self.client.put_object.call_count, 1
        )

        self.mockSleep.assert_not_called()


    def test_missing_bucket_not_retried(self):

        self.client.put_object.side_effect = (
            self.awsError("NoSuchBucket", 404)
        )

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.assertEqual(
            self.client.put_object.call_count, 1
        )

        self.mockSleep.assert_not_called()


    def test_partial_publishing_failure(self):

        self.client.put_object.side_effect = [
            {},
            self.timeoutError(),
            self.timeoutError(),
            self.timeoutError()
        ]

        with self.assertRaises(AwsPublishingError) as error:
            self.publish()

        self.assertEqual(
            error.exception.uploadedObjects,
            (self.cameraObject,)
        )

        self.assertEqual(
            self.client.put_object.call_count, 4
        )

        uploadedKeys = [
            uploadCall.kwargs["Key"]
            for uploadCall in
            self.client.put_object.call_args_list
        ]

        self.assertEqual(
            uploadedKeys,
            [
                self.cameraObject,
                self.currentObject,
                self.currentObject,
                self.currentObject
            ]
        )

        self.client.close.assert_called_once()


    def test_current_image_retry_then_success(self):

        self.client.put_object.side_effect = [
            {},
            self.timeoutError(),
            {}
        ]

        self.assertEqual(
            self.publish(),
            (self.cameraObject, self.currentObject)
        )

        uploadedKeys = [
            uploadCall.kwargs["Key"]
            for uploadCall in
            self.client.put_object.call_args_list
        ]

        self.assertEqual(
            uploadedKeys,
            [
                self.cameraObject,
                self.currentObject,
                self.currentObject
            ]
        )


    def test_invalid_jpeg_prevents_upload(self):

        self.imagePath.write_bytes(
            b"Not a valid JPEG"
        )

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.mockSession.assert_not_called()


    def test_empty_image_prevents_upload(self):

        self.imagePath.write_bytes(b"")

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.mockSession.assert_not_called()


    def test_missing_image_prevents_upload(self):

        self.imagePath.unlink()

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.mockSession.assert_not_called()


    def test_non_jpeg_image_prevents_upload(self):

        Image.new(
            "RGB", (1024, 768)
        ).save(self.imagePath, format="PNG")

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.mockSession.assert_not_called()


    def test_production_bucket_rejected(self):

        self.config["aws"]["bucket"] = (
            "whitefish-dog-park-cam"
        )

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.mockSession.assert_not_called()


    def test_production_profile_rejected(self):

        self.config["aws"]["profile"] = "default"

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.mockSession.assert_not_called()


    def test_invalid_environment_rejected(self):

        self.config["environment"] = "testing"

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.mockSession.assert_not_called()


    def test_invalid_object_name_rejected(self):

        self.cameraObject = "images/unexpected.jpeg"

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.mockSession.assert_not_called()


    def test_invalid_retry_configuration(self):

        for field in (
            "connect_timeout",
            "read_timeout",
            "max_attempts",
            "retry_delay",
            "max_retry_delay"
        ):

            originalValue = self.config["aws"][field]

            for invalidValue in (0, -1, True, "5"):

                with self.subTest(
                    field=field,
                    value=invalidValue
                ):

                    self.config["aws"][field] = (
                        invalidValue
                    )

                    with self.assertRaises(
                        AwsPublishingError
                    ):
                        validateAwsConfig(self.config)

            self.config["aws"][field] = originalValue

        self.mockSession.assert_not_called()


    def test_invalid_retry_delay_relationship(self):

        self.config["aws"]["retry_delay"] = 10
        self.config["aws"]["max_retry_delay"] = 5

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.mockSession.assert_not_called()


    def test_client_initialization_failure(self):

        self.mockSession.side_effect = (
            NoCredentialsError()
        )

        with self.assertRaises(AwsPublishingError):
            self.publish()

        self.client.put_object.assert_not_called()
        self.mockSleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()