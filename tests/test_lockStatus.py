"""Permanent regression tests for read-only lock inspection."""

import hashlib
import json
import os
import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from utilities.raspberrypi import lock_status


MODULE = "utilities.raspberrypi.lock_status"


class TestLockStatus(unittest.TestCase):

    def setUp(self):

        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)

        self.application = self.root / "park-cam-dev"
        self.application.mkdir()

        self.lock = (
            self.application / "runtime/park-cam.lock"
        )

        self.kernel = self.root / "synthetic-proc-locks"
        self.kernel.write_text("", encoding="ascii")

        self.config = {
            "locking": {
                "enabled": True,
                "lock_file": "runtime/park-cam.lock",
            }
        }

    def inspect(self, config=None):

        if config is None:
            config = self.config

        return lock_status.inspect_application_lock(
            self.application,
            config,
            proc_locks_path=self.kernel,
        )

    def create_lock(self):

        self.lock.parent.mkdir(exist_ok=True)

        self.lock.write_bytes(
            b"Synthetic lock file"
        )

        return self.lock.stat()

    def write_kernel(self, content):

        self.kernel.write_text(
            content,
            encoding="ascii",
        )

    def identity(self, metadata):

        return (
            f"{os.major(metadata.st_dev):x}:"
            f"{os.minor(metadata.st_dev):x}:"
            f"{metadata.st_ino}"
        )

    def record(
        self,
        identity,
        *,
        lock_type="FLOCK",
        mode="WRITE",
        blocked=False,
    ):

        prefix = "1: ->" if blocked else "1:"

        return (
            f"{prefix} {lock_type} ADVISORY "
            f"{mode} 123 {identity} 0 EOF\n"
        )

    def test_default_unknown_response(self):

        self.assertEqual(
            lock_status.build_lock_status(),
            {
                "enabled": None,
                "path": None,
                "status": "unknown",
            },
        )

    def test_absent_locking_configuration(self):

        self.assertEqual(
            self.inspect({})["status"],
            "unknown",
        )

    def test_non_dictionary_configuration(self):

        for config in (None, [], "invalid", 1):

            with self.subTest(config=config):

                result = (
                    lock_status.inspect_application_lock(
                        self.application,
                        config,
                        proc_locks_path=self.kernel,
                    )
                )

                self.assertEqual(
                    result["status"],
                    "unknown",
                )

    def test_unspecified_enablement(self):

        self.assertEqual(
            self.inspect(
                {"locking": {}}
            )["status"],
            "unknown",
        )

    def test_disabled_locking(self):

        with patch(
            f"{MODULE}.observe_kernel_lock"
        ) as observer:

            result = self.inspect({
                "locking": {"enabled": False}
            })

            observer.assert_not_called()

        self.assertEqual(
            result,
            {
                "enabled": False,
                "path": None,
                "status": "disabled",
            },
        )

    def test_invalid_locking_configuration(self):

        for locking in (None, [], 1, "invalid"):

            with self.subTest(locking=locking):

                self.assertEqual(
                    self.inspect({
                        "locking": locking
                    })["status"],
                    "invalid",
                )

    def test_invalid_enablement(self):

        for enabled in (None, 0, 1, "true", []):

            with self.subTest(enabled=enabled):

                self.assertEqual(
                    self.inspect({
                        "locking": {
                            "enabled": enabled,
                        }
                    })["status"],
                    "invalid",
                )

    def test_invalid_lock_path(self):

        for value in (
            "",
            " ",
            42,
            None,
            [],
            "a\x00b",
        ):

            with self.subTest(value=value):

                result = self.inspect({
                    "locking": {
                        "enabled": True,
                        "lock_file": value,
                    }
                })

                self.assertEqual(
                    result["status"],
                    "invalid",
                )

    def test_missing_lock_does_not_create_files(self):

        self.assertEqual(
            self.inspect()["status"],
            "missing",
        )

        self.assertFalse(self.lock.exists())
        self.assertFalse(self.lock.parent.exists())

    def test_existing_lock_without_kernel_record(self):

        self.create_lock()

        self.assertEqual(
            self.inspect()["status"],
            "not_observed",
        )

    def test_matching_exclusive_flock(self):

        metadata = self.create_lock()

        self.write_kernel(
            self.record(self.identity(metadata))
        )

        self.assertEqual(
            self.inspect()["status"],
            "held",
        )

    def test_unrelated_inode(self):

        metadata = self.create_lock()

        identity = (
            f"{os.major(metadata.st_dev):x}:"
            f"{os.minor(metadata.st_dev):x}:"
            f"{metadata.st_ino + 1}"
        )

        self.write_kernel(self.record(identity))

        self.assertEqual(
            self.inspect()["status"],
            "not_observed",
        )

    def test_unrelated_device(self):

        metadata = self.create_lock()

        identity = (
            f"{os.major(metadata.st_dev):x}:"
            f"{os.minor(metadata.st_dev) + 1:x}:"
            f"{metadata.st_ino}"
        )

        self.write_kernel(self.record(identity))

        self.assertEqual(
            self.inspect()["status"],
            "not_observed",
        )

    def test_blocked_lock_request(self):

        metadata = self.create_lock()

        self.write_kernel(
            self.record(
                self.identity(metadata),
                blocked=True,
            )
        )

        self.assertEqual(
            self.inspect()["status"],
            "not_observed",
        )

    def test_other_lock_type(self):

        metadata = self.create_lock()

        self.write_kernel(
            self.record(
                self.identity(metadata),
                lock_type="POSIX",
            )
        )

        self.assertEqual(
            self.inspect()["status"],
            "unknown",
        )

    def test_shared_flock(self):

        metadata = self.create_lock()

        self.write_kernel(
            self.record(
                self.identity(metadata),
                mode="READ",
            )
        )

        self.assertEqual(
            self.inspect()["status"],
            "unknown",
        )

    def test_malformed_kernel_records(self):

        self.create_lock()

        for content in (
            "malformed\n",
            "1: FLOCK ADVISORY WRITE 123 invalid 0 EOF\n",
            "invalid: FLOCK ADVISORY WRITE 123 00:01:1 0 EOF\n",
        ):

            with self.subTest(content=content):

                self.write_kernel(content)

                self.assertEqual(
                    self.inspect()["status"],
                    "unknown",
                )

    def test_matching_record_with_unrelated_malformed_record(self):

        metadata = self.create_lock()

        self.write_kernel(
            "malformed\n"
            + self.record(self.identity(metadata))
        )

        self.assertEqual(
            self.inspect()["status"],
            "held",
        )

    def test_invalid_kernel_encoding(self):

        self.create_lock()

        self.kernel.write_bytes(b"\xff\xfe")

        self.assertEqual(
            self.inspect()["status"],
            "unknown",
        )

    def test_oversized_kernel_output(self):

        self.create_lock()

        self.kernel.write_bytes(
            b"x" * (
                lock_status.MAX_PROC_LOCKS_BYTES + 1
            )
        )

        self.assertEqual(
            self.inspect()["status"],
            "unknown",
        )

    def test_missing_kernel_information(self):

        self.create_lock()
        self.kernel.unlink()

        self.assertEqual(
            self.inspect()["status"],
            "unknown",
        )

    def test_absolute_lock_path(self):

        self.create_lock()

        result = self.inspect({
            "locking": {
                "enabled": True,
                "lock_file": str(self.lock),
            }
        })

        self.assertEqual(
            result["path"],
            str(self.lock.resolve()),
        )

        self.assertEqual(
            result["status"],
            "not_observed",
        )

    def test_default_lock_path(self):

        self.create_lock()

        result = self.inspect({
            "locking": {"enabled": True}
        })

        self.assertEqual(
            result["path"],
            str(self.lock.resolve()),
        )

        self.assertEqual(
            result["status"],
            "not_observed",
        )

    def test_lock_contents_and_identity_preserved(self):

        before = self.create_lock()

        digest = hashlib.sha256(
            self.lock.read_bytes()
        ).hexdigest()

        self.inspect()

        after = self.lock.stat()

        self.assertEqual(
            hashlib.sha256(
                self.lock.read_bytes()
            ).hexdigest(),
            digest,
        )

        self.assertEqual(
            before.st_ino,
            after.st_ino,
        )

        self.assertEqual(
            before.st_dev,
            after.st_dev,
        )

        self.assertEqual(
            before.st_mtime_ns,
            after.st_mtime_ns,
        )

    def test_inspection_error_sanitized(self):

        self.create_lock()

        with patch(
            f"{MODULE}.parse_kernel_locks",
            side_effect=OSError(
                "SYNTHETIC_PRIVATE_ERROR"
            ),
        ):

            result = self.inspect()

        self.assertEqual(
            result["status"],
            "unknown",
        )

        self.assertNotIn(
            "SYNTHETIC_PRIVATE_ERROR",
            json.dumps(result),
        )

    def test_concurrent_inode_change(self):

        before = self.create_lock()

        after = SimpleNamespace(
            st_mode=before.st_mode,
            st_dev=before.st_dev,
            st_ino=before.st_ino + 1,
        )

        with patch.object(
            Path,
            "lstat",
            side_effect=[before, after],
        ):

            result = lock_status.observe_kernel_lock(
                self.lock,
                proc_locks_path=self.kernel,
            )

        self.assertEqual(result, "unknown")

    def test_concurrent_device_change(self):

        before = self.create_lock()

        after = SimpleNamespace(
            st_mode=before.st_mode,
            st_dev=before.st_dev + 1,
            st_ino=before.st_ino,
        )

        with patch.object(
            Path,
            "lstat",
            side_effect=[before, after],
        ):

            result = lock_status.observe_kernel_lock(
                self.lock,
                proc_locks_path=self.kernel,
            )

        self.assertEqual(result, "unknown")

    def test_concurrent_file_disappearance(self):

        before = self.create_lock()

        with patch.object(
            Path,
            "lstat",
            side_effect=[
                before,
                FileNotFoundError(),
            ],
        ):

            result = lock_status.observe_kernel_lock(
                self.lock,
                proc_locks_path=self.kernel,
            )

        self.assertEqual(result, "unknown")

    def test_lock_metadata_permission_error(self):

        self.create_lock()

        with patch.object(
            Path,
            "lstat",
            side_effect=PermissionError(),
        ):

            result = lock_status.observe_kernel_lock(
                self.lock,
                proc_locks_path=self.kernel,
            )

        self.assertEqual(result, "unknown")

    def test_kernel_permission_error(self):

        self.create_lock()

        with patch.object(
            Path,
            "open",
            side_effect=PermissionError(),
        ):

            self.assertEqual(
                self.inspect()["status"],
                "unknown",
            )

    def test_directory_lock_rejected(self):

        self.lock.mkdir(parents=True)

        self.assertEqual(
            self.inspect()["status"],
            "invalid",
        )

    def test_symlink_lock_rejected(self):

        self.lock.parent.mkdir()

        other = self.root / "other-file"
        other.write_bytes(b"Other file")

        self.lock.symlink_to(other)

        self.assertEqual(
            self.inspect()["status"],
            "invalid",
        )

        self.assertEqual(
            other.read_bytes(),
            b"Other file",
        )

    def test_dangling_symlink_lock_rejected(self):

        self.lock.parent.mkdir()

        self.lock.symlink_to(
            self.root / "missing-target"
        )

        self.assertEqual(
            self.inspect()["status"],
            "invalid",
        )

    def test_fifo_lock_rejected_without_opening(self):

        self.lock.parent.mkdir()

        os.mkfifo(self.lock)

        with patch.object(
            Path,
            "open",
        ) as opener:

            result = self.inspect()

            opener.assert_not_called()

        self.assertEqual(
            result["status"],
            "invalid",
        )


if __name__ == "__main__":
    unittest.main()
