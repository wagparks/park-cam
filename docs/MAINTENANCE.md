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
