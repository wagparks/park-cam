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
