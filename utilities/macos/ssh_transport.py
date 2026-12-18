"""Provide bounded SSH transport for the macOS maintenance operator.

Only explicitly supported read-only controller commands are permitted.
Remote paths are interpreted on the remote host, not on macOS.

Command construction performs no network operations.
"""

import os
import selectors
import shlex
import signal
import subprocess
import time

from dataclasses import dataclass

from utilities.macos.operator_config import (
    validate_operator_configuration,
)


SSH_EXECUTABLE = "/usr/bin/ssh"

SUPPORTED_COMMANDS = (
    "version",
    "health",
    "status",
)

COMMAND_TIMEOUT_SECONDS = 60

MAX_STDOUT_BYTES = 1024 * 1024
MAX_STDERR_BYTES = 64 * 1024


SSH_ERROR_MESSAGES = {
    "SSH_TRANSPORT_ERROR":
        "SSH transport failed",
    "SSH_TIMEOUT":
        "SSH execution timed out",
    "SSH_CONNECTION_ERROR":
        "SSH connection or session failed",
    "SSH_STDOUT_LIMIT":
        "SSH stdout limit exceeded",
    "SSH_STDERR_LIMIT":
        "SSH stderr limit exceeded",
    "SSH_EXECUTION_ERROR":
        "Unable to execute SSH transport",
    "SSH_PROCESS_TERMINATED":
        "SSH process terminated unexpectedly",
    "SSH_CLEANUP_ERROR":
        "Unable to clean up SSH process",
    "SSH_UNSUPPORTED_COMMAND":
        "Unsupported maintenance command",
}


class SSHTransportError(RuntimeError):
    """Represent a classified, sanitized SSH transport failure."""

    def __init__(
        self,
        message="SSH transport failed",
        *,
        code="SSH_TRANSPORT_ERROR",
    ):
        super().__init__(message)

        if (
            not isinstance(code, str)
            or code not in SSH_ERROR_MESSAGES
        ):
            code = "SSH_TRANSPORT_ERROR"

        self.code = code

    @property
    def public_message(self):
        """Return a fixed message safe for operator output."""

        return SSH_ERROR_MESSAGES.get(
            self.code,
            SSH_ERROR_MESSAGES["SSH_TRANSPORT_ERROR"],
        )


def _validate_command(command):
    """Permit only explicitly supported controller commands."""

    if (
        not isinstance(command, str)
        or command not in SUPPORTED_COMMANDS
    ):
        raise SSHTransportError(
            "Unsupported maintenance command",
            code='SSH_UNSUPPORTED_COMMAND',
        )

    return command


def _quote_remote_path(path):
    """Quote a validated path using remote home expansion."""

    if path.startswith("~/"):
        return '"${HOME}"/' + shlex.quote(path[2:])

    return shlex.quote(path)


def _build_remote_command(config, command):
    """Construct the remote controller invocation."""

    remote = config["remote"]

    directory = _quote_remote_path(
        remote["application_directory"]
    )

    python = _quote_remote_path(remote["python"])

    module = shlex.quote(
        remote["controller_module"]
    )

    operation = shlex.quote(command)

    return (
        f"cd {directory} && "
        f"exec {python} -B -m {module} {operation}"
    )


def build_remote_command(config, command):
    """Validate and construct a read-only remote command."""

    command = _validate_command(command)

    config = validate_operator_configuration(config)

    return _build_remote_command(config, command)


def build_ssh_arguments(config, command):
    """Build an OpenSSH argument list without a local shell."""

    command = _validate_command(command)

    config = validate_operator_configuration(config)

    ssh = config["ssh"]

    remote_command = _build_remote_command(
        config, command
    )

    return [
        SSH_EXECUTABLE,
        "-T",
        "-o", "BatchMode=yes",
        "-o", "StrictHostKeyChecking=yes",
        "-o", "ConnectionAttempts=1",
        "-o", "ForwardAgent=no",
        "-o", "ForwardX11=no",
        "-o", "ClearAllForwardings=yes",
        "-o", "ControlMaster=no",
        "-o", "ControlPath=none",
        "-o", "PermitLocalCommand=no",
        "-o", "RemoteCommand=none",
        "-o", "RequestTTY=no",
        "-o", "UpdateHostKeys=no",
        "-o", (
            "ConnectTimeout="
            f"{ssh['connect_timeout_seconds']}"
        ),
        "-o", (
            "ServerAliveInterval="
            f"{ssh['server_alive_interval_seconds']}"
        ),
        "-o", (
            "ServerAliveCountMax="
            f"{ssh['server_alive_count_max']}"
        ),
        "--",
        ssh["destination"],
        remote_command,
    ]


READ_CHUNK_BYTES = 16384
CLEANUP_TIMEOUT_SECONDS = 2


@dataclass(frozen=True)
class SSHResult:
    """Represent a completed SSH process."""

    returncode: int
    stdout: bytes
    stderr: bytes


def _terminate_process(process):
    """Terminate and reap the local SSH process group."""

    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except OSError:
        try:
            process.kill()
        except ProcessLookupError:
            pass

    try:
        process.wait(
            timeout=CLEANUP_TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired:
        raise SSHTransportError(
            "Unable to clean up SSH process",
            code='SSH_CLEANUP_ERROR',
        ) from None


def _run_bounded_process(
    arguments,
    *,
    timeout_seconds,
    max_stdout_bytes,
    max_stderr_bytes,
):
    """Execute a process with bounded time and output.

    This internal helper never invokes a local shell.
    Output is retained as bytes for subsequent protocol
    validation. Raw output is never included in exceptions.
    """

    process = None
    completed = False

    stdout = bytearray()
    stderr = bytearray()

    deadline = time.monotonic() + timeout_seconds

    try:
        process = subprocess.Popen(
            arguments,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            start_new_session=True,
            close_fds=True,
        )

        with selectors.DefaultSelector() as selector:

            selector.register(
                process.stdout,
                selectors.EVENT_READ,
                (stdout, max_stdout_bytes, "stdout"),
            )

            selector.register(
                process.stderr,
                selectors.EVENT_READ,
                (stderr, max_stderr_bytes, "stderr"),
            )

            while selector.get_map():

                remaining = deadline - time.monotonic()

                if remaining <= 0:
                    raise SSHTransportError(
                        "SSH execution timed out",
                        code='SSH_TIMEOUT',
                    )

                events = selector.select(remaining)

                if not events:
                    continue

                for key, _ in events:

                    if time.monotonic() >= deadline:
                        raise SSHTransportError(
                            "SSH execution timed out",
                            code='SSH_TIMEOUT',
                        )

                    buffer, limit, name = key.data

                    read_size = min(
                        READ_CHUNK_BYTES,
                        limit - len(buffer) + 1,
                    )

                    chunk = os.read(
                        key.fd, read_size
                    )

                    if not chunk:
                        selector.unregister(
                            key.fileobj
                        )
                        continue

                    if len(buffer) + len(chunk) > limit:
                        raise SSHTransportError(
                            f"SSH {name} limit exceeded",
                            code="SSH_STDOUT_LIMIT" if name == "stdout" else "SSH_STDERR_LIMIT",
                        )

                    buffer.extend(chunk)

        remaining = deadline - time.monotonic()

        if remaining <= 0:
            raise SSHTransportError(
                "SSH execution timed out",
                code='SSH_TIMEOUT',
            )

        returncode = process.wait(
            timeout=remaining
        )

        completed = True

        return SSHResult(
            returncode=returncode,
            stdout=bytes(stdout),
            stderr=bytes(stderr),
        )

    except subprocess.TimeoutExpired:
        raise SSHTransportError(
            "SSH execution timed out",
            code='SSH_TIMEOUT',
        ) from None

    except OSError:
        raise SSHTransportError(
            "Unable to execute SSH transport",
            code='SSH_EXECUTION_ERROR',
        ) from None

    finally:
        if process is not None:
            try:
                if not completed:
                    _terminate_process(process)
            finally:
                if process.stdout is not None:
                    process.stdout.close()

                if process.stderr is not None:
                    process.stderr.close()


def execute_ssh(config, command):
    """Execute an authorized read-only controller command.

    SSH exit code 255 represents an SSH-level failure.
    Other exit codes are preserved for controller response
    validation.

    No automatic retries are performed.
    """

    arguments = build_ssh_arguments(
        config, command
    )

    result = _run_bounded_process(
        arguments,
        timeout_seconds=COMMAND_TIMEOUT_SECONDS,
        max_stdout_bytes=MAX_STDOUT_BYTES,
        max_stderr_bytes=MAX_STDERR_BYTES,
    )

    if result.returncode == 255:
        raise SSHTransportError(
            "SSH connection or session failed",
            code='SSH_CONNECTION_ERROR',
        )

    if result.returncode < 0:
        raise SSHTransportError(
            "SSH process terminated unexpectedly",
            code='SSH_PROCESS_TERMINATED',
        )

    return result
