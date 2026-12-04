
import errno
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from parkLock import (
    applicationLock,
    validateLockConfig,
    ApplicationLockError
)


class TestApplicationLock(unittest.TestCase):

    def setUp(self):

        self.tempDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempDirectory.cleanup)

        self.lockPath = (
            Path(self.tempDirectory.name)
            / "runtime"
            / "park-cam.lock"
        )

        self.config = {
            "locking": {
                "enabled": True,
                "lock_file": str(self.lockPath)
            }
        }


    def test_lock_acquisition(self):

        with applicationLock(self.config) as acquired:

            self.assertTrue(acquired)
            self.assertTrue(self.lockPath.exists())


    def test_lock_release(self):

        with applicationLock(self.config) as acquired:

            self.assertTrue(acquired)

        with applicationLock(self.config) as acquired:

            self.assertTrue(acquired)


    def test_overlapping_execution_prevented(self):

        with applicationLock(self.config) as firstLock:

            self.assertTrue(firstLock)

            with applicationLock(self.config) as secondLock:

                self.assertFalse(secondLock)


    def test_lock_available_after_skipped_execution(self):

        with applicationLock(self.config) as firstLock:

            self.assertTrue(firstLock)

            with applicationLock(self.config) as secondLock:

                self.assertFalse(secondLock)

            with applicationLock(self.config) as thirdLock:

                self.assertFalse(thirdLock)

        with applicationLock(self.config) as finalLock:

            self.assertTrue(finalLock)


    def test_lock_released_after_exception(self):

        with self.assertRaises(RuntimeError):

            with applicationLock(self.config) as acquired:

                self.assertTrue(acquired)

                raise RuntimeError(
                    "Simulated application failure"
                )

        with applicationLock(self.config) as acquired:

            self.assertTrue(acquired)


    def test_lock_file_preserved_after_release(self):

        with applicationLock(self.config) as acquired:

            self.assertTrue(acquired)

        self.assertTrue(self.lockPath.exists())


    def test_independent_environment_locks(self):

        secondConfig = {
            "locking": {
                "enabled": True,
                "lock_file": str(
                    self.lockPath.parent / "second.lock"
                )
            }
        }

        with applicationLock(self.config) as firstLock:

            self.assertTrue(firstLock)

            with applicationLock(secondConfig) as secondLock:

                self.assertTrue(secondLock)


    def test_locking_disabled(self):

        self.config["locking"]["enabled"] = False

        with applicationLock(self.config) as acquired:

            self.assertTrue(acquired)

        self.assertFalse(self.lockPath.exists())


    def test_default_configuration(self):

        lockConfig = validateLockConfig({})

        self.assertTrue(lockConfig["enabled"])

        self.assertEqual(
            lockConfig["lock_file"],
            "runtime/park-cam.lock"
        )


    def test_invalid_enabled_setting(self):

        for invalidValue in (1, 0, "true", None):

            with self.subTest(value=invalidValue):

                self.config["locking"]["enabled"] = (
                    invalidValue
                )

                with self.assertRaises(
                    ApplicationLockError
                ):

                    validateLockConfig(self.config)


    def test_invalid_lock_file_setting(self):

        for invalidValue in ("", " ", None, 123):

            with self.subTest(value=invalidValue):

                self.config["locking"]["lock_file"] = (
                    invalidValue
                )

                with self.assertRaises(
                    ApplicationLockError
                ):

                    validateLockConfig(self.config)


    def test_runtime_directory_created(self):

        self.assertFalse(self.lockPath.parent.exists())

        with applicationLock(self.config) as acquired:

            self.assertTrue(acquired)

            self.assertTrue(
                self.lockPath.parent.is_dir()
            )


    def test_lock_file_permissions(self):

        with applicationLock(self.config) as acquired:

            self.assertTrue(acquired)

            permissions = (
                self.lockPath.stat().st_mode & 0o777
            )

            self.assertEqual(permissions, 0o600)


    def test_runtime_directory_permissions(self):

        with applicationLock(self.config) as acquired:

            self.assertTrue(acquired)

            permissions = (
                self.lockPath.parent.stat().st_mode
                & 0o777
            )

            self.assertEqual(permissions, 0o700)


    def test_symbolic_link_rejected(self):

        self.lockPath.parent.mkdir(parents=True)

        targetPath = (
            self.lockPath.parent / "target.txt"
        )

        targetPath.write_text("Original content")

        self.lockPath.symlink_to(targetPath)

        with self.assertRaises(ApplicationLockError):

            with applicationLock(self.config):
                self.fail("Symbolic link was accepted")

        self.assertEqual(
            targetPath.read_text(),
            "Original content"
        )


    def test_lock_file_permission_error(self):

        with patch(
            "parkLock.os.open",
            side_effect=PermissionError(
                errno.EACCES,
                "Simulated permission error"
            )
        ):

            with self.assertRaises(ApplicationLockError):

                with applicationLock(self.config):
                    self.fail("Lock unexpectedly acquired")


    def test_unexpected_locking_error(self):

        with patch(
            "parkLock.fcntl.flock",
            side_effect=OSError(
                errno.EIO,
                "Simulated filesystem error"
            )
        ):

            with self.assertRaises(ApplicationLockError):

                with applicationLock(self.config):
                    self.fail("Lock unexpectedly acquired")

        # Verify that the failed acquisition did not
        # prevent a subsequent successful acquisition.

        with applicationLock(self.config) as acquired:

            self.assertTrue(acquired)


if __name__ == "__main__":
    unittest.main()