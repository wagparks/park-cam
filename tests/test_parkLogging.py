
import logging
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch
from logging.handlers import RotatingFileHandler

import parkLogging


class TestParkLogging(unittest.TestCase):

    def test_log_rotation(self):

        config = {
            "logging": {
                "level": "DEBUG"
            }
        }

        with tempfile.TemporaryDirectory() as tempDirectory:

            logDirectory = Path(tempDirectory) / "logs"
            logFile = logDirectory / "park-cam.log"

            testLogger = logging.Logger("parkCam.test")

            def smallRotatingHandler(filename, *args, **kwargs):

                kwargs["maxBytes"] = 1024

                return RotatingFileHandler(
                    filename,
                    *args,
                    **kwargs
                )

            with patch.object(
                parkLogging,
                "__file__",
                str(Path(tempDirectory) / "parkLogging.py")
            ), patch(
                "parkLogging.RotatingFileHandler",
                side_effect=smallRotatingHandler
            ), patch(
                "parkLogging.logging.getLogger",
                return_value=testLogger
            ):

                logger = parkLogging.setupLogging(config)

                try:

                    for handler in logger.handlers:
                        if not isinstance(
                            handler,
                            RotatingFileHandler
                        ):
                            handler.setLevel(logging.CRITICAL)

                    for index in range(100):
                        logger.info(
                            "Rotation test %03d: %s",
                            index,
                            "X" * 200
                        )

                    self.assertTrue(logFile.exists())

                    for index in range(1, 6):
                        archive = logDirectory / (
                            f"park-cam.log.{index}"
                        )
                        self.assertTrue(archive.exists())

                    self.assertFalse(
                        (logDirectory / "park-cam.log.6").exists()
                    )

                    self.assertLessEqual(
                        logFile.stat().st_size,
                        1024
                    )

                    self.assertIn(
                        "Rotation test 099",
                        logFile.read_text()
                    )

                finally:
                    for handler in logger.handlers[:]:
                        handler.close()
                        logger.removeHandler(handler)


if __name__ == "__main__":
    unittest.main()