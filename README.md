# Whitefish Dog Park Webcam System

The park-cam application collects webcam images and
weather observations from Whitefish Dog Park in
Whitefish, Montana, processes the images, and publishes
them to Amazon S3 for display on the park website.

Website: https://www.whitefishdogpark.org

## Project objectives

- Provide reliable webcam images to park visitors.
- Display local weather observations.
- Recover gracefully from temporary equipment failures.
- Minimize the need for on-site maintenance.
- Support additional cameras through configuration.
- Protect production services during development.
- Enable future volunteers to maintain the system.

## Deployment status

As of December 12, 2026:

- Production continues to run the legacy application
  from the northCamera branch.
- The production baseline is tagged
  production-2026-12-03.
- The develop branch contains the redesigned
  application established during Phase 6 and
  subsequently validated through Phase 8F.
- The redesigned application has passed 652 automated
  tests on both the MacBook and Raspberry Pi, including
  42 end-to-end integration tests.
- Live development validation has been completed on
  the park Raspberry Pi, including scheduled execution
  of both cameras and Telegram notification delivery
  to separate development and production groups.
- The validated Phase 8F application commit is 387b000.
  Production deployment remains pending.
- Scheduled development execution is operational.
- Redesigned production deployment remains pending.

Do not assume that features described for the develop
branch are already deployed in production.

## System overview

The system consists of:

- Network-connected Amcrest cameras.
- A Raspberry Pi running Raspberry Pi OS.
- A local weather station and weather API.
- Starlink internet connectivity.
- Amazon S3 image storage.
- A Squarespace website.
- Tailscale for authorized remote administration.
- GitHub for source control and documentation.

The application selects one enabled camera per
execution, captures its image, retrieves weather
observations, processes the image, and publishes
the result.

Persistent camera state controls camera rotation and
records successful, failed, and interrupted attempts.

## Documentation

The following documentation is being developed as
part of the Phase 6 handover and maintenance effort.

| Document | Purpose |
| --- | --- |
| [Development](docs/DEVELOPMENT.md) | Developer onboarding and macOS environment setup |
| [Architecture](docs/ARCHITECTURE.md) | Application design and data flow |
| [Configuration](docs/CONFIGURATION.md) | Configuration settings and camera management |
| [Infrastructure](docs/INFRASTRUCTURE.md) | Hardware, networking and cloud services |
| [Operations](docs/OPERATIONS.md) | Routine system administration |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | Failure diagnosis and recovery |
| [Deployment](docs/DEPLOYMENT.md) | Release and rollback procedures |
| [Security](docs/SECURITY.md) | Credentials and access management |
| [Handover](docs/HANDOVER.md) | Transfer of responsibility to future volunteers |
| [Roadmap](docs/ROADMAP.md) | Development milestones and future improvements |

Detailed documentation is maintained in the docs
directory. Links will be added as documents are
completed.

## Application modules

| Module | Responsibility |
| --- | --- |
| applicationConfig.py | Configuration validation and environment safeguards |
| cameraManager.py | Camera configuration and selection |
| cameraState.py | Persistent camera state and recovery |
| genImageToAws.py | Main application orchestration |
| getSnapshot.py | Camera image acquisition |
| getWeather.py | Weather retrieval and caching |
| imageProcessor.py | Image processing and overlays |
| parkLock.py | Concurrent execution protection |
| parkLogging.py | Application logging |
| publishToAws.py | AWS image validation and publishing |

## Development environment

The application has been validated with Python 3.11
on macOS and Raspberry Pi OS Bookworm.

Use an isolated Python virtual environment and
install the dependencies listed in requirements.txt.

Pinned direct dependencies:

- boto3 1.26.27
- Pillow 9.4.0
- requests 2.28.1

A suitable DejaVu Sans font must also be installed
and configured for image processing.

## Automated testing

From the development checkout, with the virtual
environment activated:

```bash
python -m pip check
python -m unittest discover -s tests -q
```

The automated test suite uses simulated equipment
and services. It must not modify operational
camera state, production images, or credentials.

Live equipment validation is a separate activity.

## Environment separation

Development and production use separate checkouts,
configuration files, runtime files, logs, and
AWS publishing destinations.

Development must never publish images to the
production AWS bucket.

Local software development and automated testing
should normally be performed away from the
operational Raspberry Pi.

Live development testing requires additional care
because the development and production applications
currently share physical cameras and networking.

## Configuration and credentials

The repository contains example configuration files.

Operational configuration and credentials are
maintained separately and must not be committed
to Git.

Sensitive files include:

- config.json
- .webcamData.json
- .weatherStationData.json
- AWS credentials
- Telegram bot tokens and private destination identifiers

Runtime state, generated images, logs, and Python
virtual environments must also remain outside
version control.

Removing credentials from current Git tracking
does not remove them from historical commits.
Previously exposed credentials require review
and rotation.

## Maintenance principles

- Preserve production availability.
- Make small, independently testable changes.
- Validate configuration before execution.
- Use bounded network timeouts and retry policies.
- Preserve existing published images when capture
  or processing fails.
- Maintain automated regression tests.
- Update documentation alongside application code.
- Record important architectural decisions.
- Preserve a tested rollback path.

## Ownership and continuity

This system supports Whitefish Dog Park.

The software, operational knowledge, infrastructure
access, and recovery procedures should be
transferable to authorized future volunteers.

No individual volunteer should be the sole holder
of critical system knowledge or recovery credentials.

## Historical records

The atParkChangeLog.txt file is retained as a
historical project record.

Git commit history provides the detailed record
of subsequent software development.
