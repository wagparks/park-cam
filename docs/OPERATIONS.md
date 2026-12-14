# Operations Guide

## 1. Purpose

This guide describes routine operation and
maintenance of the Whitefish Dog Park webcam
system.

It is intended for authorized administrators
and future volunteer maintainers.

The guide distinguishes the existing production
implementation from the redesigned application
validated during Phase 6.

See INFRASTRUCTURE.md for equipment and network
information, CONFIGURATION.md for application
settings, and TROUBLESHOOTING.md for failure
diagnosis.

## 2. Operational objectives

The webcam system should:

- Publish current park images reliably.
- Maintain accurate image capture timestamps.
- Display available weather observations.
- Continue operating when individual cameras fail.
- Preserve previously published images during
  temporary failures.
- Recover from interrupted application execution.
- Minimize unnecessary equipment intervention.
- Protect operational credentials.
- Support authorized successor maintainers.

Operational reliability is more important than
introducing unnecessary application complexity.

## 3. Current operational baseline

As of December 12, 2026:

| Component | Status |
| --- | --- |
| Legacy production application | Operational |
| Production branch | northCamera |
| Production HEAD | See [current release baseline](DEPLOYMENT.md#3-current-release-baseline) |
| Production schedule | Every five minutes |
| Redesigned application | Development validated |
| Development branch | develop |
| Phase 6 application baseline | 9b4dc72 |
| Phase 8F validated application commit | 387b000 |
| Automated regression tests | 652 passed on MacBook and Raspberry Pi |
| Scheduled development execution | Operational |
| Telegram notifications | Both destination deliveries validated; production activation pending |
| Redesigned production deployment | Pending |

The redesigned application is not yet responsible
for the public production webcam updates.

## 4. Expected application behavior

The existing production scheduler launches
the application every five minutes.

The redesigned application processes one enabled
camera per execution.

With two enabled cameras and a five-minute
schedule, each camera would normally be attempted
every ten minutes.

Successful image updates may occur less frequently
when failures or skipped executions occur.

The redesigned application advances rotation
after a failed attempt.

An unavailable camera should not indefinitely
prevent another enabled camera from being updated.

The shared current image is updated following
successful camera-specific publication.

## 5. Operational responsibilities

The responsible administrator should:

- Monitor public webcam availability.
- Investigate persistent image update failures.
- Maintain authorized remote access.
- Protect operational credentials.
- Maintain recoverable configuration backups.
- Review application and system health.
- Coordinate equipment maintenance.
- Document significant operational changes.
- Maintain application and infrastructure guides.
- Ensure authorized successor access.

Routine operation should not require frequent
manual application execution or equipment reboots.

## 6. Routine website checks

Inspect the public webcam page at:

    https://www.whitefishdogpark.org

Verify:

- The webcam page loads.
- The expected camera images are visible.
- Image capture timestamps are reasonably current.
- Weather information appears as expected.
- Images have the expected orientation and crop.
- Park branding remains legible.
- No unexpected image distortion is present.

Compare image capture timestamps rather than
assuming that a visible image is current.

Amazon S3 can continue serving an older image
while the park application is unavailable.

Browser caching can also affect the apparent
freshness of displayed images.

Check the individual camera images when
investigating rotation or camera-specific issues.

## 7. Suggested maintenance cadence

| Frequency | Activity |
| --- | --- |
| Daily | Check public image freshness and availability |
| Weekly | Review camera reliability and application health |
| Monthly | Review system resources, logs and storage |
| Quarterly | Review backups, access and dependency status |
| Annually | Review equipment inventory and handover readiness |
| After changes | Validate affected components and document results |

These are recommended maintenance intervals,
not existing automated schedules.

Future independent monitoring should reduce
the need for manual daily checks.

## 8. Remote administration

Connect a Tailscale client using an authorized identity with
access to the shared park Raspberry Pi. The machine share
permits TCP 22 for SSH and TCP 80 for HTTP. Use the private
inventory to identify the authorized device and address.

Example connection syntax:

```bash
ssh APPLICATION_USER@TAILSCALE_ADDRESS
```

Obtain the actual connection details from
the private infrastructure inventory.

Use a lightweight SSH client for routine
administration.

The normal macOS Terminal is suitable.

Avoid unnecessary remote IDE processes on
the operational Raspberry Pi.

Perform routine source-code development and
automated testing on a separate computer.

Confirm server identity before executing
maintenance commands:

```bash
hostname
date
whoami
pwd
```

The expected park server hostname is WAGpark.

### Administrative sign-in and access checks

1. Keep the existing administrative session open when testing
   a change to email, 2FA, or recovery access.
2. In a private browser window, sign in to GitHub as `wagparks`
   with the authorized password and current 1Password TOTP.
3. In the same window, choose **Sign in with GitHub** in the
   Tailscale admin console. Verify that `wagparks.github` opens
   and the park Pi is connected and shared. Check that device
   key expiry remains disabled for unattended operation.
4. From the authorized MacBook, verify the shared Pi using
   SSH and, when needed, the existing HTTP service. Use the
   private inventory for connection details.
5. When validating GitHub access, run `ssh -T git@github.com`
   and `git ls-remote --heads origin` from the intended checkout.
   The MacBook uses an individual collaborator identity. The
   production Pi authenticates as `wagparks`. GitHub's successful
   SSH greeting normally exits with status 1 because interactive
   shell access is unavailable. Listing heads verifies repository
   read access.

Monitor `it@whitefishdogpark.org` for Tailscale account,
configuration, and security notices.

## 9. Production and development separation

The park server maintains separate application
working directories.

Production:

    ~/park-cam

Development:

    ~/park-cam-dev

Before executing application-specific commands,
confirm the intended checkout:

```bash
pwd
git branch --show-current
git rev-parse --short HEAD
git --no-pager status -sb
```

Do not assume that the current shell is in
the intended environment.

Do not use development AWS credentials for
production publishing.

Development and production share physical
cameras and network resources.

Their separate application locks do not
prevent simultaneous access to a camera
from different environments.

Coordinate live development activity with
the existing production schedule.

## 10. Read-only production inspection

The following commands inspect the existing
production checkout and scheduler:

```bash
cd ~/park-cam

git branch --show-current
git rev-parse --short HEAD
git --no-pager status -sb

crontab -l

cat ~/snapshot.sh
```

The legacy production checkout may contain
modified or untracked generated image files.

This is a known characteristic of the legacy
implementation.

Do not automatically discard those files or
reset the production checkout.

Review unexpected source-code changes separately
from expected generated artifacts.

Do not modify the production scheduler during
routine inspection.

## 11. Raspberry Pi health inspection

Useful read-only commands:

```bash
hostname
date
uptime
free -h
df -h /
vcgencmd measure_temp
vcgencmd get_throttled
ip -s link show eth0
```

Review:

- Unexpected recent reboots.
- Available memory.
- Swap usage and active memory pressure.
- Available filesystem capacity.
- Processor temperature.
- Power or throttling indicators.
- Ethernet errors and dropped packets.

Linux uses available memory for filesystem
caching.

Available memory is generally more useful
than the free memory figure alone.

Nonzero swap usage does not necessarily
indicate active memory pressure.

Ethernet packet counters are cumulative.
Compare changes over time rather than treating
a single historical count as an active failure.

## 12. System resource baseline

The following observations were recorded during
the final Phase 6 Raspberry Pi validation:

| Measurement | Observed value |
| --- | --- |
| Usable system memory | Approximately 1.8 GiB |
| Used memory | Approximately 233 MiB |
| Available memory | Approximately 1.6 GiB |
| Swap used | Approximately 15 MiB |
| Root filesystem utilization | Approximately 23 percent |
| Available filesystem space | Approximately 22 GB |
| Processor temperature | Approximately 26.7 C |
| Throttling flags | 0x0 |
| Ethernet receive errors | 0 |
| Ethernet transmit errors | 0 |

These measurements describe a healthy observed
baseline on December 8, 2026.

They are not universal operating limits.

Investigate significant sustained departures
from the baseline in the context of current
workload and environmental conditions.

## 13. Process inspection

The following commands help identify processes
consuming system resources:

```bash
ps -eo pid,ppid,user,%cpu,%mem,rss,comm \
    --sort=-rss | head -20

vmstat 1 5
```

Review unexpected processes before attempting
to terminate them.

Remote development tools may leave additional
processes running on the Raspberry Pi.

Process names alone do not establish their
purpose or ownership.

Do not terminate unfamiliar processes without
understanding their function.

Avoid collecting complete process arguments
when they could contain credentials.

## 14. System journal inspection

Persistent system logging is enabled.

Useful read-only commands:

```bash
journalctl --disk-usage

journalctl --list-boots

journalctl -b -p warning -n 100 --no-pager

journalctl -k -b -n 100 --no-pager
```

The system journal may provide evidence of:

- Operating system failures.
- Unexpected reboots.
- Network link changes.
- Storage errors.
- Memory exhaustion.
- Power-related events.
- Service failures.

Previous boot logs may be available through:

```bash
journalctl -b -1 -n 100 --no-pager
```

The previous boot command requires retained
journal data for that boot.

Some journal entries may require additional
authorized permissions.

Review diagnostic output for sensitive
information before sharing it.

## 15. Watchdog verification

The hardware watchdog is intended to recover
from certain operating system failures.

Verify the configured intervals:

```bash
systemctl show \
    -p RuntimeWatchdogUSec \
    -p RebootWatchdogUSec

sudo wdctl
```

Expected observed configuration:

- Runtime watchdog interval: 15 seconds.
- Reboot watchdog interval: 10 minutes.

Do not deliberately trigger a watchdog reboot
as part of routine maintenance.

The watchdog does not independently monitor
camera image freshness or application success.

## 16. Development application environment

Run the following commands on the Raspberry Pi
to inspect the redesigned development environment:

```bash
cd ~/park-cam-dev
source .venv/bin/activate

python --version
python -m pip check

git branch --show-current
git rev-parse --short HEAD
git --no-pager status -sb
```

The Phase 6 Raspberry Pi validation used
Python 3.11.2.

The development checkout should normally
be synchronized with an approved development
commit.

Do not automatically pull new source code
into an operational environment without
reviewing the intended changes.

## 17. Application log inspection

The redesigned application writes logs to:

    logs/park-cam.log

Inspect recent development application events:

```bash
cd ~/park-cam-dev

tail -n 100 logs/park-cam.log
```

Follow newly written log entries:

```bash
cd ~/park-cam-dev

tail -F logs/park-cam.log
```

Press Control-C to stop following the log.

This does not stop the webcam application.

Search for recent warning and error messages:

```bash
cd ~/park-cam-dev

grep -E 'WARNING|ERROR|CRITICAL' \
    logs/park-cam.log | tail -n 50
```

The application also writes console messages.

Startup failures occurring before logging
initialization may not appear in the application
log.

The legacy production application does not
necessarily use this logging implementation.

## 18. Log retention

The redesigned application uses rotating logs.

The rotation threshold is approximately
five MiB per log file.

Up to five rotated log files are retained,
in addition to the active log.

Inspect application log storage:

```bash
cd ~/park-cam-dev

du -sh logs

ls -lh logs
```

The system journal has its own separate
storage limits.

Preserve relevant logs before troubleshooting
or changing application versions.

Do not delete active logs as a routine
maintenance procedure.

Application logs are operational data and
are excluded from Git.

## 19. Camera state inspection

The redesigned application records persistent
camera state in:

    runtime/cameraState.json

Inspect development camera state without
modifying it:

```bash
cd ~/park-cam-dev
source .venv/bin/activate

python - <<'PY'
import json
from pathlib import Path

path = Path("runtime/cameraState.json")

if not path.is_file():
    print("Camera state file is not present.")
else:
    state = json.loads(path.read_text())
    print(json.dumps(state, indent=2))
PY
```

The command assumes the standard runtime
state file location.

If the configured path differs, consult
CONFIGURATION.md.

The state file may not exist before the
first application execution.

Inspect the last attempted camera, last
successful camera, individual camera status,
and failure counters.

Do not manually edit the state file during
routine operations.

## 20. Interpreting camera state

| Status | Meaning |
| --- | --- |
| never_attempted | No recorded camera attempt |
| in_progress | Attempt started but not finalized |
| success | Required processing completed |
| failure | Attempt failed |
| partial_failure | Some required publication completed |
| interrupted | Previous unfinished attempt recovered |

A success status does not necessarily mean
AWS publishing was enabled.

Review the last AWS success timestamp
when investigating publication freshness.

A historical failure count greater than zero
does not necessarily indicate an active fault.

Consecutive failures are more useful for
identifying a current recurring problem.

An in_progress status can be normal while
the application is executing.

An unfinished attempt is recovered during
the next normal application execution.

## 21. Application lock inspection

The redesigned application uses an exclusive
nonblocking file lock.

The standard development lock file is:

    runtime/park-cam.lock

The file normally remains on disk even
when no application is running.

Use the following diagnostic command to
check the standard lock without deleting
or creating the file:

```bash
cd ~/park-cam-dev
source .venv/bin/activate

python - <<'PY'
import fcntl
from pathlib import Path

path = Path("runtime/park-cam.lock")

if not path.is_file():
    print("Lock file is not present.")
else:
    with path.open("rb") as handle:
        try:
            fcntl.flock(
                handle,
                fcntl.LOCK_EX | fcntl.LOCK_NB
            )
        except BlockingIOError:
            print("Application lock is occupied.")
        else:
            print("Application lock is available.")
            fcntl.flock(handle, fcntl.LOCK_UN)
PY
```

This command briefly acquires and releases
an available lock.

Run it outside an expected application
startup window where practical.

The result describes lock availability
at the time of inspection only.

Never delete the lock file to clear an
occupied application lock.

## 22. Weather cache inspection

The redesigned application maintains a
weather cache at the standard location:

    runtime/lastWeather.json

Inspect the development cache:

```bash
cd ~/park-cam-dev
source .venv/bin/activate

python - <<'PY'
import json
from pathlib import Path

path = Path("runtime/lastWeather.json")

if not path.is_file():
    print("Weather cache is not present.")
else:
    data = json.loads(path.read_text())
    print(json.dumps(data, indent=2))
PY
```

The cache contains normalized weather
observations rather than the weather API
authentication endpoint.

A missing cache is not necessarily a failure.

The application may continue publishing
camera images when weather is unavailable.

Review observation timestamps and configured
freshness thresholds when diagnosing stale
weather information.

Do not display the private weather API
configuration during routine inspection.

## 23. Development AWS identity verification

The development application uses a dedicated
AWS credentials profile.

The following command verifies the identity
and lists development bucket objects without
uploading or deleting anything:

```bash
cd ~/park-cam-dev
source .venv/bin/activate

python - <<'PY'
import boto3

session = boto3.Session(
    profile_name="dogpark-dev",
    region_name="us-east-2"
)

sts = session.client("sts")
try:
    identity = sts.get_caller_identity()
    print("AWS identity:", identity["Arn"])
finally:
    sts.close()

s3 = session.client("s3")
try:
    paginator = s3.get_paginator("list_objects_v2")

    for page in paginator.paginate(
        Bucket="whitefish-dog-park-cam-dev",
        Prefix="images/"
    ):
        for item in page.get("Contents", []):
            print(
                item["Key"],
                item["Size"],
                item["LastModified"]
            )
finally:
    s3.close()
PY
```

This command makes authenticated AWS requests.

It does not require installation of the AWS CLI.

Confirm that the returned identity is the
authorized development identity.

Review account identifiers before sharing
the diagnostic output externally.

Do not substitute production credentials
without an authorized production procedure.

## 24. Published image verification

The development bucket contains the following
expected image objects:

    images/currentImageEast.jpeg
    images/currentImageNorth.jpeg
    images/currentImage.jpeg

Inspect the metadata for each object:

```bash
cd ~/park-cam-dev
source .venv/bin/activate

python - <<'PY'
import boto3

session = boto3.Session(
    profile_name="dogpark-dev",
    region_name="us-east-2"
)

client = session.client("s3")

try:
    for key in (
        "images/currentImageEast.jpeg",
        "images/currentImageNorth.jpeg",
        "images/currentImage.jpeg"
    ):
        metadata = client.head_object(
            Bucket="whitefish-dog-park-cam-dev",
            Key=key
        )

        print(key)
        print("  Modified:", metadata["LastModified"])
        print("  Bytes:", metadata["ContentLength"])
        print("  Type:", metadata["ContentType"])
finally:
    client.close()
PY
```

This command does not modify S3 objects.

An object may be absent before its first
successful publication.

Metadata inspection does not independently
validate JPEG decoding or image appearance.

S3 modification time represents object
publication time, not necessarily the
original camera capture time.

## 25. Controlled manual execution

Manual execution of the redesigned application
is an operational action, not a read-only
diagnostic procedure.

It can:

- Contact a physical camera.
- Retrieve weather observations.
- Update the weather cache.
- Modify persistent camera state.
- Write application logs.
- Publish development S3 images.

Before manually executing the application:

1. Confirm the intended environment.
2. Verify the application configuration.
3. Confirm the AWS publishing destination.
4. Review the current production schedule.
5. Avoid overlapping physical camera requests.
6. Confirm that manual execution is authorized.

The development execution command is:

```bash
cd ~/park-cam-dev
source .venv/bin/activate

python genImageToAws.py
result=$?

printf 'Application exit status: %s\n' "$result"
```

Do not use this command as an automatic
response to every stale image.

A successful exit can also represent an
execution skipped because the lock was occupied.

Review logs, camera state and S3 metadata
to establish the actual result.

## 26. Post-execution verification

After an authorized development execution,
verify:

- The expected camera was attempted.
- The attempt was finalized in persistent state.
- Successful image processing was recorded.
- AWS publication completed when enabled.
- The selected camera-specific image was updated.
- The shared current image was updated.
- The other camera-specific image was preserved.
- The application lock was released.
- No unexpected temporary files remain.
- Production configuration and scheduling
  were not modified.

When AWS publishing is disabled, do not
expect S3 objects or AWS success timestamps
to advance.

When an execution fails, preserve relevant
logs and state before attempting recovery.

## 27. Temporary file inspection

The redesigned application uses temporary
files when persisting state and weather data.

Inspect the standard development runtime
directory:

```bash
cd ~/park-cam-dev

ls -la runtime
```

Expected persistent runtime files may include:

- cameraState.json
- lastWeather.json
- park-cam.lock

Validation backups and preserved corrupted
state files may also be present.

Do not assume that every additional file
is an orphaned temporary file.

The application contains cleanup procedures
for recognized temporary file patterns.

Do not indiscriminately remove runtime
files or directories.

## 28. Automated regression testing

Routine automated testing should normally
take place on the development computer.

Run from the development checkout:

```bash
cd ~/Developer/park-cam-dev
source .venv/bin/activate

python -m pip check
python -m unittest discover -s tests -q
```

The Phase 6 baseline contains 626 tests.

The tests include 38 end-to-end integration
tests using simulated equipment and services.

Testing on the Raspberry Pi is also useful
before deployment, but consumes additional
system resources.

Coordinate Raspberry Pi regression testing
with operational requirements.

Do not interpret successful simulated tests
as proof that physical cameras, AWS access,
or internet connectivity are currently healthy.

## 29. Dependency maintenance

Direct Python dependency versions are
recorded in requirements.txt.

The Phase 6 baseline uses:

- boto3 1.26.27
- Pillow 9.4.0
- requests 2.28.1

These versions were retained for compatibility
with the existing application environment.

They require a future security and
compatibility review.

Do not independently upgrade dependencies
on the production Raspberry Pi.

Evaluate upgrades in development, update
requirements.txt, run regression tests,
and perform controlled live validation.

A successful pip check confirms installed
dependency compatibility according to package
metadata.

It does not establish that dependencies
are free of security vulnerabilities.

## 30. Operating system maintenance

Review Raspberry Pi OS updates periodically.

A read-only review of locally available
package update information can use:

```bash
apt list --upgradable
```

The result depends on the freshness of
the local package metadata.

Installing updates or refreshing package
metadata is a separate maintenance action.

Before significant operating system updates:

- Confirm recoverable backups.
- Review compatibility requirements.
- Establish an appropriate maintenance window.
- Review expected service interruptions.
- Confirm recovery and rollback options.
- Validate the application after maintenance.

Do not combine a major operating system
upgrade with an unrelated application release.

## 31. Backup maintenance

Maintain protected backups of:

- Operational application configuration.
- Camera credentials and configuration.
- Weather API configuration.
- AWS access recovery information.
- Scheduler configuration.
- System logging configuration.
- Watchdog configuration.
- Persistent camera state where practical.
- Infrastructure inventory.

Use an appropriate protected credential
storage system for authentication secrets.

Do not commit operational backups to Git.

A complete tested Raspberry Pi disaster
recovery backup remains an outstanding
infrastructure improvement.

Backup success should eventually be verified
through a controlled restoration exercise.

## 32. Equipment maintenance

Periodically review the condition of:

- Camera mounting hardware.
- Camera lenses and housings.
- Outdoor Ethernet connectors.
- Ethernet cables.
- PoE switch.
- Raspberry Pi enclosure and power supply.
- Starlink equipment.
- Weather station equipment.

Physical maintenance must be coordinated
with park operations.

Avoid unnecessary equipment resets.

Record the date and nature of equipment
replacement or configuration changes.

Where practical, change one component at
a time during fault investigation.

## 33. Incident handling

When an operational failure is detected:

1. Record the time and observed symptom.
2. Identify the affected environment.
3. Determine whether one or all cameras
   are affected.
4. Check remote connectivity.
5. Preserve relevant logs and state.
6. Review scheduler and application health.
7. Identify the likely failing subsystem.
8. Select the least disruptive recovery action.
9. Verify recovery.
10. Record the outcome and unresolved issues.

See TROUBLESHOOTING.md for symptom-specific
diagnostic procedures.

Do not assume that a successful reboot
establishes the underlying failure cause.

## 34. Maintenance records

Significant operational changes should
include the following information:

| Field | Description |
| --- | --- |
| Date and time | Include timezone |
| Administrator | Person responsible |
| Environment | Development or production |
| Reason | Problem or intended improvement |
| Observations | Relevant diagnostic evidence |
| Action | Changes performed |
| Validation | Tests and operational checks |
| Outcome | Success, failure or partial recovery |
| Follow-up | Remaining work or investigation |

Do not include passwords, access keys,
API tokens, or private credential URLs.

Preserve the historical atParkChangeLog.txt
file as part of the project record.

Future operational record storage should
be agreed with the organization.

## 35. Operational monitoring roadmap

The redesigned application implements per-camera failure
and recovery notifications.

The default threshold is two consecutive unsuccessful cycles
for the same camera. These cycles may fail during capture,
processing, or AWS publication.

A confirmed failure notification opens a reported incident.
A subsequent successful cycle produces a recovery notification.
Repeated failures during the same reported incident do not
generate duplicate confirmed failure notifications.

Notification state is persisted in cameraState.json.
Ambiguous delivery outcomes require review and are not
automatically resent. Known retryable delivery failures may
be retried subject to the attempt limit and retry delay.

Development and production messages use distinct prefixes
and separately configured private destinations.

Do not deliberately disrupt production services to test
notification delivery. Use isolated automated tests and
approved development fault tests.

The application cannot send alerts while the Raspberry Pi
is offline or unable to execute. Independent monitoring
remains a future capability.

Implemented operational monitoring includes:

- Per-camera failure detection.
- Camera recovery notifications.
- Application-side notification duplicate suppression.
- Unattended development execution.

Both development and production Telegram destination deliveries
were confirmed on December 12, 2026, using isolated sender tests.
The administrator confirmed receipt of both messages on the iPhone.
Production activation remains pending.

Future independent operational monitoring is planned
to include:

- Independent Raspberry Pi availability checks.
- Independent published image freshness checks.
- External notification capability during
  park infrastructure failures.

A Docker-based monitoring application on
a separate Mac mini is proposed.

Independent monitoring is important because
a failed park server may be unable to
report its own failure.

These capabilities must not be represented
as operational until implemented and validated.

## 36. Operational safety principles

- Confirm the environment before executing commands.
- Prefer read-only inspection before making changes.
- Preserve evidence before restarting equipment.
- Keep development and production isolated.
- Coordinate access to shared physical cameras.
- Never expose operational credentials.
- Do not delete persistent application lock files.
- Do not reset camera state without a recovery plan.
- Do not upgrade production dependencies casually.
- Verify recovery rather than assuming success.
- Record significant changes and unresolved issues.
- Maintain documentation alongside the application.

This guide describes the known operational
baseline as of December 8, 2026.

Update it as scheduling, notification,
deployment and monitoring capabilities evolve.
