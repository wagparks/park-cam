# Maintenance Controller

## Purpose

The Whitefish Dog Park maintenance controller provides a
structured command-line interface for Raspberry Pi maintenance
and operational diagnostics.

The controller is intended to support both direct execution
on the Raspberry Pi and future remote operation through a
macOS operator utility.

## Implementation Status

Controller version: `0.1.0`

JSON response schema version: `1`

Currently implemented commands:

- `version`
- `health`

Both commands are read-only.

Maintenance windows, scheduler coordination, application
validation, persistent maintenance state, and recovery
operations are not yet implemented.

The current controller must not be considered a complete
maintenance management system.

## Architecture

| Component | Responsibility |
| --- | --- |
| `utilities/raspberrypi/maintenance.py` | Command parsing, dispatch, and JSON responses |
| `utilities/raspberrypi/system_health.py` | Read-only Linux system health collection |
| `utilities/raspberrypi/maintenance_config.py` | Maintenance configuration loading and validation |
| `utilities/macos/operator_config.py` | macOS operator configuration loading and validation |
| `utilities/configuration.py` | Shared utility configuration support |

The controller and system health collector use only Python
standard-library dependencies and approved internal modules.

The implemented commands do not require a private
maintenance configuration file.

## Command Execution

Run commands from the repository root using the application
Python virtual environment.

### Help

~~~sh
.venv/bin/python -B -m utilities.raspberrypi.maintenance --help
~~~

Help output is human-readable and is not part of the JSON
response protocol.

### Version

~~~sh
.venv/bin/python -B -m utilities.raspberrypi.maintenance version
~~~

The version command reports:

- Controller version
- Response schema version
- Python version
- Operating system
- CPU architecture
- Supported commands

The version command supports macOS and Linux.

### System Health

~~~sh
.venv/bin/python -B -m utilities.raspberrypi.maintenance health
~~~

The health command collects Linux system health information.

Executing the health command on macOS returns a structured
unsupported-platform error with exit code 4.

For interactive inspection, JSON output may be formatted
using Python's JSON utility:

~~~sh
.venv/bin/python -B -m utilities.raspberrypi.maintenance health \
    | .venv/bin/python -m json.tool
~~~

Automated callers must capture the controller's original
exit code. A shell pipeline may otherwise report only the
exit status of its final command.

## JSON Response Protocol

Normal command execution produces one JSON object followed
by a newline on standard output.

The response envelope contains:

| Field | Meaning |
| --- | --- |
| `schema_version` | Integer response schema version |
| `command` | Requested command, or null for invalid arguments |
| `success` | Boolean indicating command execution success |
| `timestamp` | UTC ISO 8601 timestamp with second precision |
| `data` | Command-specific result, or null on failure |
| `error` | Structured error object, or null on success |

Example successful version response:

~~~json
{
  "schema_version": 1,
  "command": "version",
  "success": true,
  "timestamp": "2026-12-17T20:49:45Z",
  "data": {
    "controller_version": "0.1.0",
    "response_schema_version": 1,
    "python_version": "3.11.18",
    "platform": "Darwin",
    "architecture": "arm64",
    "supported_commands": [
      "version",
      "health"
    ]
  },
  "error": null
}
~~~

Example unsupported-platform response:

~~~json
{
  "schema_version": 1,
  "command": "health",
  "success": false,
  "timestamp": "2026-12-17T20:49:45Z",
  "data": null,
  "error": {
    "code": "UNSUPPORTED_PLATFORM",
    "message": "Linux is required for system health reporting"
  }
}
~~~

Unexpected operational exceptions are represented by
sanitized error messages rather than raw exception details.

## Exit Codes

| Code | Meaning | Implementation status |
| --- | --- | --- |
| 0 | Successful command execution | Implemented |
| 1 | Operational error | Implemented |
| 2 | Invalid command or arguments | Implemented |
| 3 | Configuration error | Reserved |
| 4 | Unsupported platform | Implemented |
| 5 | Safety restriction | Reserved |

Automated callers should evaluate both the process exit
code and the JSON response.

## System Health Metrics

The health response includes the hostname, platform,
kernel version, architecture, and collected metrics.

| Metric | Source | Units |
| --- | --- | --- |
| `uptime_seconds` | `/proc/uptime` | Whole seconds |
| `load_average` | `os.getloadavg()` | 1-, 5-, and 15-minute load averages |
| `memory` | `/proc/meminfo` | Bytes and percent |
| `root_filesystem` | `shutil.disk_usage()` | Bytes and percent |
| `thermal_zone0_celsius` | `/sys/class/thermal/thermal_zone0/temp` | Degrees Celsius |

### Memory

Memory utilization is calculated from total memory minus
available memory.

Available memory is obtained from the Linux `MemAvailable`
field, rather than the `MemFree` field.

### Filesystem

Filesystem utilization is calculated as used bytes divided
by total filesystem capacity.

The reported percentage may differ from the Linux `df`
percentage when filesystem blocks are reserved.

### Temperature

Temperature is obtained from Linux thermal zone 0 and
converted from millidegrees Celsius to degrees Celsius.

Thermal zone 0 is not assumed to represent CPU temperature
on every Linux installation.

### Missing or Invalid Metrics

Individual unavailable or invalid metrics are represented
by JSON null values.

The response includes:

- `unavailable_metrics`: names of unavailable metrics
- `collection_complete`: whether every metric was collected

A partial collection may return exit code 0 and
`success: true`.

A successful collection does not establish that the system
is healthy. Even when every metric is unavailable, the
current collector can return a successful but incomplete
collection response.

No warning thresholds, severity classifications, or
automated health decisions are currently implemented.

## Safety Boundaries

The implemented controller commands do not:

- Modify application configuration files.
- Modify scheduler entries.
- Create persistent maintenance state.
- Acquire or remove application lock files.
- Execute external shell commands.
- Modify operating system settings.
- Access AWS resources.
- Contact cameras or other remote services.
- Require elevated privileges.

The controller accepts only explicitly implemented commands.

Existing production and development application locks
remain independent. Future maintenance operations must
coordinate both environments before accessing shared
camera resources.

## Configuration

Maintenance and macOS operator configuration schemas
already exist independently of the controller commands.

Public examples:

- `utilities/raspberrypi/config/config.example.json`
- `utilities/macos/config/config.example.json`

Private configuration files must remain excluded from
version control.

The current version and health commands do not load these
configuration files.

## Regression Testing

Run the maintenance controller regression tests:

~~~sh
.venv/bin/python -B -m unittest discover \
    -s tests -p 'test_maintenanceController.py' -v
~~~

Run the system health regression tests:

~~~sh
.venv/bin/python -B -m unittest discover \
    -s tests -p 'test_systemHealth.py' -v
~~~

Run the complete repository regression suite:

~~~sh
.venv/bin/python -B -m unittest discover -s tests -q
~~~

Initial validation on December 17, 2026:

| Test suite | Result |
| --- | --- |
| Maintenance controller | 21 passed |
| System health collector | 37 passed |
| Complete repository suite | 844 passed |

Validation was performed on Apple Silicon macOS using
Python 3.11.18.

Linux metric collection was tested using simulated data
and mocked operating system interfaces.

The actual macOS unsupported-platform response was
validated through the controller module entry point.

## Remaining Validation

The following activities remain pending:

- Actual Raspberry Pi system health collection.
- Verification of the Raspberry Pi thermal zone identity.
- Raspberry Pi-specific throttling and power diagnostics.
- Remote execution through SSH.
- macOS operator integration.
- Maintenance configuration integration.
- Application and scheduler status reporting.
- Maintenance state and lifecycle management.
- Maintenance recovery and overdue handling.

No production deployment is implied by completion of
the controller foundation.

## Related Documentation

- [Development](DEVELOPMENT.md)
- [Architecture](ARCHITECTURE.md)
- [Configuration](CONFIGURATION.md)
- [Operations](OPERATIONS.md)
- [Deployment](DEPLOYMENT.md)
- [Security](SECURITY.md)
- [Troubleshooting](TROUBLESHOOTING.md)
- [Roadmap](ROADMAP.md)

## Application Status Inspection (v0.2.0)

Controller version 0.2.0 implements three read-only commands:

- `version`: controller and response protocol information.
- `health`: Linux system health observations.
- `status`: production and development application observations.

This section supersedes earlier descriptions of version 0.1.0
and statements identifying `status` as an unimplemented command.
Earlier version examples are historical illustrations.

The `validate` command and maintenance lifecycle operations
remain unimplemented.

### Running the status command

On a supported Linux system, from the controller checkout:

~~~bash
.venv/bin/python -m utilities.raspberrypi.maintenance status
~~~

The controller uses its private maintenance configuration
at `utilities/raspberrypi/config/config.json`.

The maintenance configuration must satisfy the existing
schema, ownership, permission and path isolation requirements.

The public configuration example is not a substitute for
the private runtime configuration.

The status command does not accept an arbitrary configuration
path or application command through the command line.

On macOS, the status command returns exit code 4 with
the `UNSUPPORTED_PLATFORM` error code.

### Response protocol

The existing response schema version remains 1.

A successful response contains independent production
and development observations under `data.applications`.

Each application record contains:

| Field | Purpose |
| --- | --- |
| `directory` | Application directory availability |
| `configuration` | Basic JSON and environment identity inspection |
| `python` | Expected virtual environment interpreter availability |
| `repository` | Local Git branch and commit observations |
| `locking` | Explicit locking configuration and kernel observations |
| `scheduler` | Scheduler script and current user cron observations |

The maintenance lifecycle is represented by
`data.maintenance.status = "not_implemented"`.

A successful response means the controller completed
its collection operation. It does not mean that either
application is healthy, operational or ready for deployment.

Missing or unavailable individual observations can appear
in a successful response.

Invalid maintenance configuration produces exit code 3
and `CONFIGURATION_ERROR`.

Unexpected operational errors produce exit code 1
and `OPERATIONAL_ERROR`.

### Directory and Python inspection

Directory inspection reports the configured application path
and an availability status.

Possible directory and interpreter statuses include:

- `available`
- `missing`
- `inaccessible`
- `invalid`
- `unknown`

Python inspection checks the expected `.venv/bin/python`
path for an executable regular file.

Virtual environment interpreter symlinks are supported.

The interpreter is not executed. Availability does not
establish its Python version, dependency compatibility,
virtual environment integrity or ability to run the application.

Legacy applications using a different interpreter location
may report the expected interpreter as missing.

### Basic application configuration inspection

Each application configuration is read once per application
status collection.

The same parsed configuration snapshot is used for
environment identity and locking observations.

The reader accepts regular JSON files up to 1 MiB.
It uses read-only, nonblocking file access and refuses
final-component symbolic links at the point of opening.

Duplicate JSON keys, nonstandard JSON constants,
invalid encoding and malformed JSON are rejected.

Application configuration inspection reports only:

- Availability or validity status.
- Recognized environment identity.
- Whether the declared environment matches the expected one.
- Validation scope.

Validation scope is `basic` or `none`.

Basic validation is not equivalent to the application's
full configuration validator.

The status collector does not import or execute either
target application's configuration validation code.

Legacy configurations without a recognized environment
declaration are reported as invalid for this inspection.

Missing, malformed or environment-mismatched configurations
prevent lock inspection.

Raw configuration contents and credential fields are not
included in the response.

The legacy application configuration reader does not impose
the private maintenance configuration's exact 0600 mode
requirement.

### Git repository inspection

Repository inspection uses local Git metadata to observe
the branch and full commit identifier.

A detached HEAD is represented by a null branch value.

The controller checks the repository root before reporting
repository identity.

Git commands use fixed argument lists, disabled terminal
prompts, disabled optional locks and a five-second timeout
per invocation.

Inherited Git environment overrides are removed.

The controller does not fetch, pull, push, checkout,
reset or otherwise intentionally modify the repository.

Repository observations do not establish working tree
cleanliness, remote synchronization, branch authorization
or deployment suitability.

Branch and commit observations can change concurrently.

### Lock inspection

The controller does not acquire application locks.

It inspects explicitly declared locking configuration
and observes Linux kernel lock records in `/proc/locks`.

The default lock path is `runtime/park-cam.lock` when
locking is explicitly enabled and no path is supplied.

Possible lock observations are:

| Status | Meaning |
| --- | --- |
| `disabled` | Locking explicitly disabled |
| `missing` | Configured lock file not found |
| `held` | Matching exclusive FLOCK record observed |
| `not_observed` | No matching exclusive FLOCK record observed |
| `unknown` | Insufficient or ambiguous information |
| `invalid` | Invalid locking configuration or file type |

The collector matches filesystem device and inode identity
and checks for identity changes during observation.

Blocked lock requests are not counted as held locks.

Kernel lock data is limited to 4 MiB.

A lock file's existence does not establish lock ownership.
An absent kernel record does not establish that an
application is idle.

The kernel view can be affected by process namespaces,
permissions, concurrent changes and parser limitations.

Final-component lock symlinks are rejected when detected,
but path checks are not an atomic filesystem security boundary.

The collector does not create, delete, open for writing,
acquire or release application lock files.

### Scheduler inspection

Scheduler inspection separately reports script availability
and recognized scheduling references.

The configured scheduler paths come from the private
maintenance configuration.

The collector reads the current user's crontab once
and shares that snapshot between both environments.

The only crontab operation is a fixed-argument invocation
of `crontab -l`, with a five-second timeout.

Crontab output is subject to a 1 MiB acceptance limit
after subprocess capture.

The scheduler response contains:

- `script_status`
- `schedule_status`
- `matching_entries`

Schedule status values are:

| Status | Meaning |
| --- | --- |
| `configured` | At least one recognized invocation |
| `not_observed` | No recognized invocation in the inspected snapshot |
| `unknown` | Unavailable or ambiguous scheduling information |

The matching entry count represents recognized invocations,
not necessarily every possible invocation.

Direct absolute-path invocations and selected explicit
shell invocations are recognized.

Complex shell syntax, redirections, variable expansion,
relative paths and unsupported cron syntax may produce
unknown observations.

Indirect invocations through other absolute-path executables
may not be recognized.

The parser does not fully validate cron timing expressions.

Only the current user's crontab is inspected.
System crontabs, other users' crontabs and systemd timers
are outside the current implementation.

A configured entry does not establish that the cron daemon
is running or that scheduled executions succeed.

A missing script may still have a configured schedule.

Raw crontab contents are not returned.

### Safety boundaries

The status command is diagnostic only.

It does not:

- Start or stop either application.
- Execute scheduler scripts or target Python interpreters.
- Modify crontabs.
- Acquire application locks.
- Create maintenance state.
- Contact cameras or AWS services.
- Authorize maintenance or deployment operations.

Production and development may share physical camera
resources even when their application locks are independent.

All observations are point-in-time and are not an atomic
snapshot of the complete system.

Normal filesystem access may update operating system
access metadata. Read-only refers to the absence of
intentional application or scheduler state changes.

### Development validation checkpoint

As of December 17, 2026, the permanent regression suite
contains 973 passing tests on Apple Silicon macOS using
Python 3.11.18.

The status milestone adds 129 permanent tests:

- 12 status controller tests.
- 34 lock inspection tests.
- 36 scheduler inspection tests.
- 47 application status tests.

Kernel lock and crontab behavior are tested using synthetic
data and mocked operations.

Local Git inspection is also tested against temporary
repositories.

Actual Raspberry Pi behavior, SSH operator integration
and GitHub workflow execution remain to be validated.

### Future hardening and capabilities

Before enabling maintenance operations:

- Validate real Raspberry Pi lock and scheduler observations.
- Verify production and development configuration compatibility.
- Strengthen kernel record and cron parsing where necessary.
- Review path resolution and concurrent filesystem changes.
- Review response serialization failure handling.
- Implement the macOS SSH operator interface.
- Implement full application validation.
- Design and test coordinated scheduler suspension and draining.
- Implement persistent maintenance state and recovery.
- Implement overdue maintenance monitoring.

No status observation alone authorizes these operations.

---

## macOS Remote Maintenance Operator (v0.1.0)

### Purpose and Implementation Status

The macOS operator provides a read-only interface to the Raspberry Pi
maintenance controller through native OpenSSH.

It is intended for interactive administration from the MacBook and
Mac mini, and as a foundation for future automated monitoring.

| Component | Version |
|---|---|
| Raspberry Pi maintenance controller | 0.2.0 |
| Controller response schema | 1 |
| macOS operator | 0.1.0 |
| Operator error schema | 1 |

Implementation and local regression validation were completed on
December 18, 2026.

Live Raspberry Pi integration and Mac mini deployment remain pending.
Local test success does not establish production connectivity or
production configuration compatibility.

### Supported Commands

| Command | Purpose |
|---|---|
| `version` | Inspect remote controller version and capabilities |
| `health` | Collect remote system health information |
| `status` | Inspect production and development application status |

All three commands are read-only.

The operator does not implement maintenance entry, extension,
exit, recovery, deployment, application restart, scheduler changes,
camera configuration changes, or operating system updates.

A successful response means that the requested inspection completed.
It does not necessarily mean that the Raspberry Pi or application
is healthy.

### Architecture

```text
MacBook / Mac mini
        |
        | Bash convenience script (optional)
        v
macOS Python operator
        |
        | Private operator configuration
        | Native OpenSSH transport
        | Existing Tailscale connectivity
        v
Raspberry Pi maintenance controller
        |
        | Read-only inspection
        v
Structured JSON response
        |
        | Bounded transport capture
        | Strict response validation
        v
Operator stdout / stderr / exit status
```

The implementation is divided into the following components:

| File | Responsibility |
|---|---|
| `utilities/macos/operator_config.py` | Private configuration validation |
| `utilities/macos/ssh_transport.py` | SSH command construction and bounded execution |
| `utilities/macos/controller_response.py` | Controller response validation |
| `utilities/macos/operator.py` | Operator CLI and error handling |
| `utilities/macos/operator-common.sh` | Shared convenience-script implementation |
| `utilities/macos/park-version.sh` | Version convenience command |
| `utilities/macos/park-health.sh` | Health convenience command |
| `utilities/macos/park-status.sh` | Status convenience command |

### Prerequisites

The operator requires:

- A configured local project checkout.
- The project Python 3.11 virtual environment.
- Native macOS OpenSSH at `/usr/bin/ssh`.
- Working Tailscale connectivity to the Raspberry Pi.
- A trusted SSH host key.
- Working noninteractive SSH authentication.
- A valid private macOS operator configuration.
- A compatible maintenance controller installed on the Raspberry Pi.

The convenience scripts use the Bash version supplied by macOS.

No additional third-party Python packages, Homebrew packages, or
`jq` installation are required by the operator.

The existing application development environment remains required.

### Private Operator Configuration

The default private configuration is:

```text
utilities/macos/config/config.json
```

The tracked configuration example is:

```text
utilities/macos/config/config.example.json
```

The example describes the supported configuration structure.

The private configuration must:

- Use schema version 1.
- Be owned by the current operating-system user.
- Have file permissions `0600`.
- Be a regular file, not a symbolic link.
- Remain excluded from Git.
- Contain the correct SSH destination and remote application paths.

Do not commit private configuration files, SSH credentials,
private keys, or camera credentials.

The SSH destination may use an existing SSH host alias.

The remote application directory and Python interpreter must
identify the intended Raspberry Pi development installation.

The configured controller module is restricted to:

```text
utilities.raspberrypi.maintenance
```

Alternate configuration paths must be absolute.

The operator does not create SSH keys, enroll Tailscale devices,
accept new SSH host keys, or modify SSH configuration.

### Direct Python Interface

From the project root:

```bash
.venv/bin/python -B -m utilities.macos.operator --help

.venv/bin/python -B -m utilities.macos.operator version

.venv/bin/python -B -m utilities.macos.operator health

.venv/bin/python -B -m utilities.macos.operator status
```

An alternate private configuration can be selected with:

```bash
.venv/bin/python -B -m utilities.macos.operator \
    status --config /absolute/path/to/operator-config.json
```

Except for help and local argument validation, these commands
are intended to initiate remote SSH operations.

Do not execute remote commands until the integration prerequisites
have been reviewed.

### Bash Convenience Commands

The convenience scripts provide a human-friendly interface:

```bash
./utilities/macos/park-version.sh

./utilities/macos/park-health.sh

./utilities/macos/park-status.sh
```

By default, successful controller responses and structured remote
failure responses are formatted using Python's standard library:

```bash
python -m json.tool
```

The scripts locate the project virtual environment automatically.
Manual virtual-environment activation is not required.

They can be invoked using their absolute paths from another
working directory.

For machine consumption, use the `--raw` option:

```bash
./utilities/macos/park-health.sh --raw

./utilities/macos/park-status.sh --raw
```

Raw mode directly executes the Python operator and preserves
its compact JSON output and exit status.

Alternate configuration:

```bash
./utilities/macos/park-status.sh \
    --config /absolute/path/to/operator-config.json
```

Local help does not require SSH connectivity:

```bash
./utilities/macos/park-health.sh --help
```

The scripts do not modify shell startup files or install global
commands.

### SSH Transport Security

The operator uses native OpenSSH without invoking a local shell
for SSH command execution.

The transport applies the following controls:

- Noninteractive authentication.
- Strict SSH host-key verification.
- One connection attempt.
- No automatic retry.
- No pseudo-terminal allocation.
- No agent forwarding.
- No X11 forwarding.
- No configured port forwarding.
- No SSH connection multiplexing.
- No local command execution through SSH configuration.
- No configured remote-command override.
- No automatic host-key updates.

Remote command construction uses validated configuration values,
restricted command names, and shell-safe argument construction.

Existing local SSH configuration remains part of the trusted
environment. Review SSH aliases, proxy configuration, identity
selection, and related settings before deployment.

These controls are not a substitute for protecting the local
operating-system account and SSH configuration.

### Transport Resource Limits

| Resource | Limit |
|---|---:|
| Local transport execution deadline | 60 seconds |
| Captured stdout | 1 MiB |
| Captured stderr | 64 KiB |
| SSH connection attempts | 1 |

SSH connection and server-alive settings are separately configurable
within the supported configuration limits.

Stdout and stderr are collected concurrently.

The transport detects output-limit violations during collection
and attempts to terminate and clean up the local process group.

The local execution deadline is not a guarantee of remote command
cancellation. Remote processes may require separate investigation
following an interrupted connection.

The operator does not automatically retry failed commands.

### Controller Response Contract

The remote controller returns one newline-terminated JSON object.

The operator validates:

- UTF-8 encoding.
- Exactly one JSON response line.
- Response size.
- JSON syntax.
- Duplicate object keys, including nested objects.
- Nonstandard and nonfinite numeric values.
- Required envelope fields.
- Response schema version.
- Requested command identity.
- UTC timestamp syntax and calendar validity.
- Success and failure envelope consistency.
- Controller exit-code consistency.
- Structured controller error fields.

Unexpected remote stderr is treated as a protocol failure when
validating a controller response.

A valid response is forwarded as structured JSON.

The operator does not independently validate every command-specific
data field or establish the freshness of the remote timestamp.

The controller response remains a distinct contract from the
macOS operator's local error response.

### Output Streams

| Condition | Stdout | Stderr |
|---|---|---|
| Valid controller success | Controller JSON | Empty |
| Valid controller failure | Controller JSON | Empty |
| Local operator failure | Normally empty | Operator error JSON |
| Wrapper-local failure | Normally empty | Wrapper error JSON |
| Help | Human-readable help | Normally empty |

The direct Python interface and raw convenience mode produce
compact JSON for normal controller responses.

The default convenience mode formats controller JSON for humans.

Local operator errors are not passed through the JSON formatter.

If an operator failure produces no stdout, the convenience script
preserves the original failure exit code without invoking the
formatter.

Output-stream failures are handled where possible. Data already
written to an output stream cannot be retracted.

### Exit Status

Valid remote controller exit codes are preserved.

| Exit code | Meaning |
|---:|---|
| 0 | Successful controller inspection |
| 1 | Controller operational error |
| 2 | Invalid arguments or unsupported command |
| 3 | Controller configuration error |
| 4 | Unsupported controller platform |
| 5 | Reserved controller safety restriction |
| 10 | Local operator configuration error |
| 11 | SSH transport error |
| 12 | Controller response protocol error |
| 13 | Local operational or wrapper environment error |
| 14 | Output stream or JSON formatting error |
| 130 | Operator interruption |

Exit code 2 may originate from either the local interface or
the remote controller.

The output stream and structured error source identify the
failure domain.

Exit code 5 is reserved for future controller safety restrictions;
the current read-only commands do not implement maintenance
lifecycle operations.

### Structured Operator Errors

Local operator errors use an independent JSON envelope.

Illustrative example:

```json
{
    "operator_schema_version": 1,
    "operator_version": "0.1.0",
    "source": "macos_operator",
    "command": "health",
    "success": false,
    "timestamp": "2026-12-18T16:00:00Z",
    "error": {
        "code": "SSH_TIMEOUT",
        "message": "SSH operation timed out"
    }
}
```

The timestamp and message above are illustrative.

Operator error codes include:

| Error code | Failure domain |
|---|---|
| `INVALID_ARGUMENTS` | Local CLI validation |
| `LOCAL_CONFIGURATION_ERROR` | Private configuration |
| `CONTROLLER_PROTOCOL_ERROR` | Remote response validation |
| `LOCAL_OPERATIONAL_ERROR` | Unexpected local failure |
| `OUTPUT_STREAM_ERROR` | Local output failure |
| `OPERATOR_INTERRUPTED` | Interrupted operator |

SSH transport failures use more specific error classifications.

### Structured SSH Transport Errors

All SSH transport errors use operator exit code 11.

| Error code | Meaning |
|---|---|
| `SSH_TRANSPORT_ERROR` | Generic transport failure |
| `SSH_TIMEOUT` | Local execution deadline exceeded |
| `SSH_CONNECTION_ERROR` | SSH returned exit status 255 |
| `SSH_STDOUT_LIMIT` | Captured stdout limit exceeded |
| `SSH_STDERR_LIMIT` | Captured stderr limit exceeded |
| `SSH_EXECUTION_ERROR` | Local process execution failure |
| `SSH_PROCESS_TERMINATED` | Unexpected process termination |
| `SSH_CLEANUP_ERROR` | Transport cleanup failure |
| `SSH_UNSUPPORTED_COMMAND` | Command outside the supported boundary |

Public transport messages are sanitized.

Raw SSH diagnostics are not forwarded as operator error messages.

An SSH exit status of 255 does not independently distinguish
authentication, host-key verification, DNS, routing, or other
SSH connection failures.

### Wrapper Errors

The convenience scripts have a smaller local error envelope.

Illustrative example:

```json
{
    "source": "macos_wrapper",
    "success": false,
    "error": {
        "code": "JSON_FORMAT_ERROR",
        "message": "Unable to format operator response"
    }
}
```

Wrapper-local errors may include:

- `INVALID_ARGUMENTS`
- `WRAPPER_PATH_ERROR`
- `PYTHON_ENVIRONMENT_ERROR`
- `JSON_FORMAT_ERROR`

The wrapper preserves the original operator failure exit status
when both the operator and formatter fail.

Early shell startup failures may occur before the structured
wrapper error handler is available.

### Automated Monitoring Considerations

Future monitoring software should prefer the direct Python interface
or the convenience scripts with `--raw`.

Monitoring software must inspect:

1. Process exit status.
2. The appropriate output stream.
3. JSON envelope type and schema version.
4. The response success field.
5. Command-specific health and status data.
6. Response timestamps and freshness requirements.

A successful inspection is not equivalent to a healthy application.

A future monitoring implementation should define independent
connectivity, controller availability, application health,
webcam freshness, retry, alerting, and recovery policies.

Docker-based monitoring and Telegram notifications are planned
future capabilities, not part of operator version 0.1.0.

### Validation Status

The December 18, 2026 development checkpoint was validated on:

| Component | Environment |
|---|---|
| Operating system | macOS 27.3 |
| Architecture | Apple Silicon arm64 |
| Python | 3.11.18 |
| Bash | 3.2.57 |
| OpenSSH | 10.6p1 |

Permanent regression coverage added by this milestone:

| Test module | Tests |
|---|---:|
| `test_sshTransport.py` | 58 |
| `test_controllerResponse.py` | 58 |
| `test_macosOperator.py` | 74 |
| `test_operatorWrappers.py` | 34 |
| Total new tests | 224 |
| Total project regression tests | 1197 |

All 1197 tests passed during final integrated validation, with
zero failures, errors, skips, or observed resource cleanup warnings.

Validation included actual local wrapper-to-operator execution
using deliberately unavailable configuration files.

Successful remote responses and SSH transport behavior were
tested using controlled simulations and local subprocesses.

No Raspberry Pi connection or production operation was performed
during this development milestone.

### Outstanding Integration Work

Before operational use:

1. Review the Raspberry Pi development installation.
2. Verify private operator configuration and SSH trust.
3. Validate noninteractive SSH authentication.
4. Confirm compatible remote controller version and schema.
5. Execute the read-only version command.
6. Execute and inspect the health command.
7. Execute and inspect the status command.
8. Confirm that webcam production operation remains unaffected.
9. Validate Mac mini installation and configuration.
10. Review interruption behavior during a live SSH session.

Maintenance lifecycle commands remain outside the implemented
read-only command boundary.
