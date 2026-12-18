# Developer Environment and Onboarding

Whitefish Dog Park (WAG)

## Purpose

This document describes how authorized developers establish,
validate and maintain an isolated macOS development environment
for the Whitefish Dog Park camera application.

Local development and automated testing are independent of
production access and operational credentials.

## Platform Compatibility

The development environment has been validated on Apple Silicon
running macOS 27.3 with Python 3.11.18.

Intel Mac compatibility and other macOS versions have not yet
been independently validated.

The prerequisite checker recognizes both arm64 and x86_64
Mac architectures. Recognition does not constitute independent
platform validation.

Do not assume that the default python3 executable is compatible.

The application currently requires Python 3.11.x.

## New Developer Onboarding

### 1. Obtain Repository Access

Request authorized access from the Dog Park IT administrator.

Use an individually assigned GitHub identity with the appropriate
repository permissions. Do not share another administrator's
personal credentials.

Clone the repository:

```bash
git clone git@github.com:wagparks/park-cam.git park-cam-dev
cd park-cam-dev
git switch develop
```

Confirm the active branch:

```bash
git branch --show-current
git status --short
```

The normal development branch is develop.

### 2. Install Base Development Prerequisites

Required system tools:

- Git
- OpenSSH
- Bash
- Python 3.11.x

If Homebrew is installed, Python 3.11 may be installed using:

```bash
brew install python@3.11
```

Alternative Python installations are supported.

Confirm the selected interpreter:

```bash
python3.11 --version
```

If Python 3.11 is installed at a nonstandard location, set
WAG_PYTHON311 to the appropriate executable path.

Both macOS development utilities honor this environment variable.

Optional development tools:

- Homebrew
- Apple developer tools
- Visual Studio Code
- Tailscale

Tailscale is needed for authorized remote park access but is
not required for local development or automated testing.

### 3. Validate Bootstrap Prerequisites

From the repository root:

```bash
./utilities/macos/check-prerequisites.sh --bootstrap
```

Bootstrap validation checks:

- macOS platform and recognized processor architecture
- Required system tools
- Git working tree
- Python 3.11 interpreter
- Required Python standard library modules
- Repository requirements files
- Optional development tools

The checker does not install software, modify configuration,
access credentials or connect to remote systems.

Optional tool warnings do not cause validation failure.

Resolve required prerequisite failures before continuing.

### 4. Establish the Development Environment

From the repository root:

```bash
./utilities/macos/setup-development.sh --setup
```

The setup utility:

1. Validates bootstrap prerequisites.
2. Creates a repository-local .venv when necessary.
3. Installs development dependencies into a new environment.
4. Validates the complete development environment.
5. Runs the automated regression test suite.

A successful setup concludes with RESULT: PASS.

An existing valid Python 3.11 virtual environment is preserved.

Existing packages are not automatically modified or upgraded.

An incomplete or incompatible environment causes setup to stop.
Existing files are preserved for inspection.

Symbolic links used as the virtual environment directory
are rejected.

The setup utility does not install system software, modify shell
profiles, configure credentials or connect to the Raspberry Pi.

### 5. Validate an Existing Development Environment

```bash
./utilities/macos/setup-development.sh --check
```

Check mode does not create an environment or install packages.

It validates the existing environment and runs the automated
regression test suite.

To validate prerequisites without running the regression suite:

```bash
./utilities/macos/check-prerequisites.sh --development
```

Development prerequisite validation includes:

- Bootstrap prerequisites
- Isolated Python 3.11 virtual environment
- Exact application dependency versions
- Application dependency imports
- Python package dependency consistency

A successful prerequisite check does not establish remote
authorization or connectivity.

## Python Environment

Always use the project virtual environment for application
development and automated testing.

```bash
.venv/bin/python --version
```

Optional shell activation:

```bash
source .venv/bin/activate
```

Explicit use of .venv/bin/python is preferred in documented
commands because it avoids reliance on shell activation.

Do not install project dependencies into the system Python
environment.

## Dependency Management

The repository maintains separate dependency declarations:

| File | Purpose |
| --- | --- |
| requirements.txt | Application runtime dependencies |
| requirements-dev.txt | Development dependencies |
| utilities/macos/requirements.txt | macOS operator utility dependencies |
| utilities/raspberrypi/requirements.txt | Raspberry Pi maintenance utility dependencies |

Application dependency versions are pinned and validated.

Development requirements currently include the application
requirements. Automated tests use the Python standard library.

The macOS operator utilities currently require no additional
third-party Python packages.

Dependency changes must be intentional, reviewed and tested.

Do not automatically upgrade application dependencies as part
of developer onboarding.

## Automated Regression Testing

Run the complete regression suite from the repository root:

```bash
.venv/bin/python -B -m unittest discover -s tests -q
```

For verbose test output:

```bash
.venv/bin/python -B -m unittest discover -s tests -v
```

Run the macOS utility regression tests independently:

```bash
.venv/bin/python -B -m unittest discover -s tests -p test_macosUtilities.py -v
```

All regression tests must pass before development changes are
considered ready for integration.

The number of tests will increase as the application evolves.

## Local Operator Configuration

The macOS operator configuration example is maintained at:

    utilities/macos/config/config.example.json

The corresponding local configuration file is:

    utilities/macos/config/config.json

Local configuration is separate from application configuration.

Create a local configuration only when required for authorized
operator activities.

The example configuration is version controlled. The local
config.json file is excluded from Git.

To create a private local configuration without overwriting
an existing file:

```bash
(
    umask 077
    set -C
    cat utilities/macos/config/config.example.json > utilities/macos/config/config.json
)
```

Review the example values with the Dog Park IT administrator
before attempting remote operations.

The configuration includes:

- Configuration schema version
- SSH destination
- SSH connection timeout
- SSH keepalive settings
- Remote application directory
- Remote Python executable
- Remote controller module

The example SSH destination is wagpark.

The example remote application directory is ~/park-cam-dev.

These are configuration examples, not authorization to connect
to a remote system.

The operator configuration loader provides schema validation
and private configuration loading.

The remote maintenance controller referenced by the example
configuration is under development. The presence of a valid
configuration does not establish that remote maintenance
operations are available.

## Development and Production Isolation

Development and production environments must remain isolated.

Local development and automated regression testing do not
require production credentials.

Before conducting live integration testing, obtain authorization
and verify the intended environment.

Development activities must not:

- Publish images to production storage.
- Modify production application configuration.
- Interrupt production scheduled execution.
- Use another administrator's personal credentials.
- Commit credentials or private configuration to Git.

Remote access, cloud credentials and operational authorization
are configured separately from local development setup.

Refer to SECURITY.md, INFRASTRUCTURE.md and DEPLOYMENT.md
for additional guidance.

## Troubleshooting

### Python 3.11 Not Found

Install Python 3.11 or set WAG_PYTHON311 to the appropriate
executable path.

Repeat bootstrap validation.

### Existing Virtual Environment Is Incompatible

The setup utility preserves the existing environment.

Inspect the reported failure before making changes.

Do not delete or replace an existing environment automatically.

### Dependency Version Mismatch

Review the pinned application requirements and installed
package versions.

Resolve the mismatch intentionally and repeat validation.

Do not perform an unrestricted package upgrade.

### Optional Tool Warning

Install the optional tool only when required for the
developer's assigned responsibilities.

Optional tool warnings alone do not prevent local development.

### Regression Test Failure

Review the failing tests before proceeding.

Use verbose test output to investigate failures.

Do not deploy application changes while required regression
tests are failing.

### Remote Access Failure

Local development validation does not test remote connectivity.

Verify authorization and remote access configuration separately
with the Dog Park IT administrator.

## Developer Onboarding Acceptance Checklist

- [ ] Individual GitHub access authorized.
- [ ] Repository cloned successfully.
- [ ] Development branch selected.
- [ ] Python 3.11 interpreter available.
- [ ] Bootstrap prerequisite validation passed.
- [ ] Isolated development environment established.
- [ ] Application dependency validation passed.
- [ ] Complete regression test suite passed.
- [ ] Development and production isolation understood.
- [ ] Credential handling requirements understood.
- [ ] Remote access authorized separately, when required.

Local development onboarding is complete when all applicable
local development requirements have been satisfied.

Remote operational authorization is a separate acceptance
activity.

## Related Documentation

- [Architecture](ARCHITECTURE.md)
- [Configuration](CONFIGURATION.md)
- [Infrastructure](INFRASTRUCTURE.md)
- [Operations](OPERATIONS.md)
- [Troubleshooting](TROUBLESHOOTING.md)
- [Deployment](DEPLOYMENT.md)
- [Security](SECURITY.md)
- [Handover](HANDOVER.md)
- [Roadmap](ROADMAP.md)

## Raspberry Pi Maintenance Controller

The read-only maintenance controller currently provides
version reporting and Linux system health collection.

See [Maintenance Controller](MAINTENANCE.md) for the
command interface, JSON response protocol, exit codes,
health metrics, safety boundaries, and regression tests.

On macOS, the version command is supported directly.
The health command intentionally returns an unsupported
platform response. Linux health collection is covered by
simulated regression tests.

## Application Status Inspection (v0.2.0)

The Raspberry Pi maintenance controller now supports
`version`, `health` and `status`.

See [MAINTENANCE.md](MAINTENANCE.md) for the response
protocol, observation semantics and safety boundaries.

The status implementation is divided into:

- `utilities/raspberrypi/application_status.py`
- `utilities/raspberrypi/lock_status.py`
- `utilities/raspberrypi/scheduler_status.py`

Permanent regression coverage includes:

- `tests/test_statusController.py`
- `tests/test_applicationStatus.py`
- `tests/test_lockStatus.py`
- `tests/test_schedulerStatus.py`

Run the complete regression suite from the repository root:

~~~bash
.venv/bin/python -B -m unittest discover -s tests -q
~~~

The December 17, 2026 development checkpoint contains
973 passing permanent regression tests.

Application status collection is Linux-only.
macOS development tests use synthetic kernel records,
mocked crontab access and temporary Git repositories.

Do not interpret a successful status response as permission
to perform deployment or maintenance operations.

Actual Raspberry Pi validation remains pending.

---

## macOS Remote Operator Development (v0.1.0)

### Development Milestone

Completed local implementation and regression validation on
December 18, 2026.

The macOS operator provides a read-only SSH interface to the
Raspberry Pi maintenance controller version 0.2.0.

Supported commands are `version`, `health`, and `status`.

See [MAINTENANCE.md](MAINTENANCE.md) for the complete operator
architecture, configuration requirements, command usage,
security controls, JSON contracts, and exit-code definitions.

Live Raspberry Pi integration remains pending.

### Implementation Files

| File | Responsibility |
|---|---|
| `utilities/macos/ssh_transport.py` | Secure SSH construction and bounded execution |
| `utilities/macos/controller_response.py` | Strict controller response validation |
| `utilities/macos/operator.py` | JSON-first operator CLI |
| `utilities/macos/operator-common.sh` | Shared Bash wrapper implementation |
| `utilities/macos/park-version.sh` | Version convenience command |
| `utilities/macos/park-health.sh` | Health convenience command |
| `utilities/macos/park-status.sh` | Status convenience command |

The existing operator configuration loader and shared utility
configuration loader are reused without modification.

The Raspberry Pi controller and webcam application source
were not modified during this milestone.

### Development Environment

The implementation was validated using:

| Component | Version |
|---|---|
| macOS | 27.3 |
| Architecture | Apple Silicon arm64 |
| Python | 3.11.18 |
| Native Bash | 3.2.57 |
| Native OpenSSH | 10.6p1 |
| OpenSSH cryptographic library | LibreSSL 3.3.6 |

Use the existing project virtual environment and development
setup procedures.

No additional third-party Python dependencies were introduced.

The convenience scripts use Python's standard library JSON
formatter rather than requiring `jq`.

Maintain compatibility with the Bash version supplied by macOS.

The implementation does not depend on VS Code, Warp, or a
particular interactive terminal application.

### Local Development Commands

The following commands are safe local checks and do not require
a Raspberry Pi connection:

```bash
.venv/bin/python -B -m utilities.macos.operator --help

./utilities/macos/park-version.sh --help

./utilities/macos/park-health.sh --help

./utilities/macos/park-status.sh --help
```

Invoking an actual operator command without `--help` may
initiate a remote SSH connection.

Do not use live commands as routine unit tests.

### Permanent Regression Tests

| Test module | Tests |
|---|---:|
| `tests/test_sshTransport.py` | 58 |
| `tests/test_controllerResponse.py` | 58 |
| `tests/test_macosOperator.py` | 74 |
| `tests/test_operatorWrappers.py` | 34 |
| Total new tests | 224 |

The project regression suite increased from 973 to 1197 tests
during this milestone.

All 1197 tests passed final integrated validation on the
MacBook, with zero failures, errors, skips, or observed
resource cleanup warnings.

Run the complete regression suite:

```bash
.venv/bin/python -B -W error::ResourceWarning \
    -m unittest discover -s tests -v
```

Run the operator-specific regression modules:

```bash
for module in \
    test_sshTransport.py \
    test_controllerResponse.py \
    test_macosOperator.py \
    test_operatorWrappers.py
do
    .venv/bin/python -B -W error::ResourceWarning \
        -m unittest discover \
        -s tests \
        -p "$module" \
        -v || break
done
```

Validate Bash source syntax:

```bash
for script in \
    utilities/macos/operator-common.sh \
    utilities/macos/park-version.sh \
    utilities/macos/park-health.sh \
    utilities/macos/park-status.sh
do
    /bin/bash -n "$script" || break
done
```

Test method names must be unique within each test class.
Identical method names in different test classes are valid.

Platform-specific integration tests must report unsupported
platforms as explicit skips rather than silently returning
without performing their assertions.

### Test Isolation

Permanent operator regression tests use:

- Simulated SSH responses.
- Controlled local subprocesses.
- Temporary private configuration files.
- Isolated project directories.
- The actual Python standard library JSON formatter.
- Actual local CLI and wrapper invocation.
- Explicit timeout and resource cleanup checks.

Tests must not require production SSH credentials, camera
credentials, AWS credentials, or access to the Raspberry Pi.

Private configuration files must remain ignored and untracked.

Do not print private configuration contents in development
diagnostics.

### Portability

The convenience scripts resolve the project directory and
virtual environment relative to their installed location.

Do not hardcode a developer's home directory, SSH destination,
Tailscale address, or remote application directory.

Use private operator configuration for machine-specific settings.

The MacBook and Mac mini should use independent local
configuration files and their own development environments.

Do not commit virtual environments or private configurations.

Actual Mac mini deployment and Intel macOS compatibility
have not yet been validated.

### Development Safety Boundary

This milestone implements read-only diagnostics.

Maintenance lifecycle commands, application restarts, deployment,
scheduler changes, and automated recovery remain unimplemented.

Future changes must preserve:

- Explicit command allowlists.
- Strict SSH host-key verification.
- Noninteractive authentication.
- Bounded subprocess execution.
- Bounded stdout and stderr collection.
- Structured and sanitized local errors.
- Controller response schema validation.
- Exit-code preservation.
- Private configuration isolation.
- Regression test independence from production infrastructure.

Existing local SSH configuration is part of the trusted
execution environment.

Static source checks are supplementary and do not constitute
a comprehensive security audit.

### Next Development Milestone

Complete controlled Raspberry Pi integration before adding
maintenance lifecycle operations.

Review remote development installation, controller compatibility,
private configuration, SSH trust, and noninteractive authentication.

Validate the read-only commands individually while confirming
that production webcam updates remain unaffected.

Subsequent work includes Mac mini deployment, monitoring policy,
Docker-based monitoring, Telegram notifications, and controlled
maintenance lifecycle capabilities.

Do not interpret the current local regression results as
confirmation of live remote integration.
