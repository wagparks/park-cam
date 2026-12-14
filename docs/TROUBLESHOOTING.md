# Troubleshooting Guide

## 1. Purpose

This guide provides diagnostic and recovery
procedures for the Whitefish Dog Park webcam
system.

It is organized around observable symptoms
rather than individual Python modules.

Read OPERATIONS.md for routine diagnostic
commands and INFRASTRUCTURE.md for equipment
and network information.

This guide describes the known infrastructure
and Phase 6 application baseline as of
December 8, 2026.

The legacy production application and redesigned
development application have different logging,
locking, configuration, and state mechanisms.

Confirm which implementation is affected
before following application-specific procedures.

## 2. Troubleshooting principles

Always:

- Record the original symptom and time.
- Identify the affected environment.
- Preserve available diagnostic evidence.
- Prefer read-only inspection.
- Identify the likely failing subsystem.
- Change one component at a time.
- Verify recovery independently.
- Record unresolved issues.

Avoid restarting equipment before collecting
available evidence.

A successful restart demonstrates recovery
but does not necessarily establish the
underlying failure cause.

Do not expose credentials in diagnostic
commands, screenshots, or shared output.

## 3. Initial symptom assessment

| Symptom | Initial investigation |
| --- | --- |
| Website unavailable | Website hosting and DNS |
| All webcam images stale | Server, scheduler, network, AWS |
| One camera image stale | Camera connectivity, capture, rotation |
| Weather information stale | Weather API and cache |
| Incorrect image appearance | Camera settings and image processing |
| Raspberry Pi unreachable | Power, Starlink, network, Tailscale |
| Repeated skipped executions | Application lock and running processes |
| Application exits immediately | Configuration and Python environment |
| Camera image updated but shared image stale | Partial AWS publication |
| Unexpected server reboot | System journal, power and watchdog |

A visible image does not establish that
the webcam application is currently healthy.

Previously published S3 objects can remain
available during an infrastructure outage.

## 4. Diagnostic decision tree

```mermaid
flowchart TD
    Start[Webcam problem reported] --> Site{Website available?}
    Site -->|No| Web[Check website hosting and DNS]
    Site -->|Yes| Images{Images current?}
    Images -->|Yes| Appearance[Check weather and image appearance]
    Images -->|No| S3{Direct S3 images current?}
    S3 -->|Yes| Cache[Check website integration and caching]
    S3 -->|No| Pi{Raspberry Pi reachable?}
    Pi -->|No| Network[Check power Starlink and Tailscale]
    Pi -->|Yes| Schedule[Check scheduler and application activity]
    Schedule --> Logs[Review logs and camera state]
    Logs --> Fault[Identify failing subsystem]
    Fault --> Recovery[Apply least disruptive recovery]
    Recovery --> Verify[Verify recovery and record outcome]
```

The decision tree is a starting point.

More than one subsystem may be affected
during a single incident.

## 5. Identify the affected environment

On the Raspberry Pi, confirm the hostname:

```bash
hostname
date
whoami
```

Inspect the intended application checkout:

```bash
pwd
git branch --show-current
git rev-parse --short HEAD
git --no-pager status -sb
```

Current legacy production:

- Directory: park-cam
- Branch: northCamera
- Expected HEAD: see [current release baseline](DEPLOYMENT.md#3-current-release-baseline)

Current redesigned development:

- Directory: park-cam-dev
- Branch: develop
- Phase 6 application baseline: 9b4dc72

Do not assume that development application
failures explain production website problems.

The environments share physical equipment
but use separate application checkouts
and AWS publishing destinations.

## 6. Website unavailable

If the public park website cannot be opened:

1. Check another website to verify local
   internet connectivity.
2. Try another browser or device.
3. Determine whether the entire park website
   or only its webcam content is affected.
4. Review Squarespace service availability.
5. Review domain and DNS configuration
   through authorized administrative access.
6. Check direct S3 image availability.

A Squarespace or DNS failure does not
necessarily indicate a Raspberry Pi failure.

Do not modify DNS records or restart park
equipment without evidence that those
components are involved.

## 7. Website images appear stale

Compare the displayed image capture timestamps.

Check the individual camera images and
the shared current image.

The existing production scheduler launches
the application every five minutes.

With two enabled cameras, the redesigned
application would normally attempt each
camera every ten minutes under the same
scheduling interval.

These are expected attempt intervals,
not guaranteed successful update intervals.

Refresh the browser and compare direct
S3 image metadata before concluding that
the application has stopped.

The image capture timestamp and S3 object
modification timestamp represent different
events.

## 8. Direct S3 image inspection

The existing production bucket provides
public access to the published webcam images.

The following command requests HTTP metadata
without downloading complete images:

```bash
for image in \
    currentImageEast.jpeg \
    currentImageNorth.jpeg \
    currentImage.jpeg
do
    printf '\n===== %s =====\n' "$image"

    curl --silent --show-error --head \
        --connect-timeout 5 \
        --max-time 15 \
        "https://whitefish-dog-park-cam.s3.us-east-2.amazonaws.com/images/$image"
done
```

Review:

- HTTP response status.
- Last-Modified header.
- Content-Type header.
- Content-Length header.

An HTTP 200 response indicates that an
object was returned successfully.

It does not establish that the image is
current or that its JPEG content is valid.

An HTTP error may indicate an access policy,
object availability, DNS, or network issue.

For authenticated development S3 inspection,
use the procedures in OPERATIONS.md.

## 9. Raspberry Pi unreachable remotely

If SSH access through Tailscale fails:

1. Verify the administrator computer has
   working internet connectivity.
2. Confirm Tailscale is connected locally.
3. Review the park server status in the
   authorized Tailscale administration interface.
4. Review Starlink service status.
5. Determine whether the park cameras remain
   accessible through their authorized interface.
6. Attempt local access at the park if practical.

A failed remote connection does not establish
that the Raspberry Pi has stopped operating.

The Tailscale connection, internet connection,
SSH service, or operating system may be affected.

Do not repeatedly restart unrelated equipment.

## 10. Local network access

If remote access fails but the park internet
connection appears operational, local access
may provide additional evidence.

At the park:

- Connect to the authorized park Wi-Fi.
- Verify the local network connection.
- Check the Raspberry Pi local address.
- Attempt local SSH access.
- Check the camera management interfaces.

Obtain actual device addresses from the
protected infrastructure inventory.

A device appearing in the Starlink connected
device list does not prove that its operating
system is responsive.

An earlier Raspberry Pi connectivity incident
required a power restart.

The underlying cause was not established.

Persistent system logging and the hardware
watchdog were subsequently enabled.

## 11. Tailscale service diagnostics

When local Raspberry Pi access is available,
inspect the Tailscale service:

```bash
systemctl status tailscaled --no-pager

tailscale status

journalctl -u tailscaled -b -n 100 --no-pager
```

Review whether the service is running
and whether the device remains enrolled
in the authorized tailnet.

Diagnostic output may contain device names,
addresses, and account information.

Review it before sharing externally.

Do not log out, reset enrollment, or
remove the device as an initial diagnostic
action.

Such actions can eliminate the remaining
remote access path.

## 12. Scheduler not executing

The existing production scheduler uses cron.

Inspect the current configuration:

```bash
crontab -l

systemctl status cron --no-pager

journalctl -u cron -b -n 100 --no-pager

ls -l ~/snapshot.sh

cat ~/snapshot.sh
```

Expected legacy production schedule:

```cron
*/5 * * * * /home/bill/snapshot.sh
```

Review:

- Whether the cron service is running.
- Whether the expected entry exists.
- Whether the launcher script exists.
- Whether its permissions are appropriate.
- Whether the script selects the correct
  application directory.
- Whether the required Python interpreter
  and dependencies are available.

A cron launch record does not establish
that the application completed successfully.

The redesigned development scheduler has
not yet been established.

Do not add or modify cron entries during
routine diagnosis.

## 13. Application startup failure

If the redesigned application exits before
camera capture begins, investigate:

- Missing or invalid config.json.
- Incorrect checkout directory name.
- Incorrect environment setting.
- Missing Python dependencies.
- Invalid runtime paths.
- Missing font file.
- Invalid AWS configuration.
- Invalid Telegram configuration.
- File permission errors.

Inspect the development Python environment:

```bash
cd ~/park-cam-dev
source .venv/bin/activate

python --version
python -m pip check

git branch --show-current
git rev-parse --short HEAD
```

Use the read-only configuration validation
procedure in CONFIGURATION.md.

Do not print complete operational configuration
files into shared diagnostic output.

Startup failures may occur before the
application file logger is initialized.

Review console output or scheduler diagnostics
when the application log contains no
corresponding entry.

## 14. Application log diagnosis

For the redesigned development application:

```bash
cd ~/park-cam-dev

tail -n 100 logs/park-cam.log

grep -E 'WARNING|ERROR|CRITICAL' \
    logs/park-cam.log | tail -n 50
```

Review the sequence of events surrounding
the failed execution.

Determine whether the application reached:

- Configuration validation.
- Lock acquisition.
- Camera selection.
- Camera capture.
- Weather retrieval.
- Image processing.
- AWS publication.
- Final camera state persistence.

The final error message may describe the
consequence of an earlier failure.

Review preceding messages before selecting
a recovery action.

Rotated application logs may contain older
incident evidence.

The legacy production application does not
necessarily produce equivalent log records.

## 15. Application lock occupied

An occupied application lock may indicate
that another execution is still running.

This is normal during active processing.

Repeated skipped executions may indicate
that an execution is taking longer than
expected or has become stuck.

Use the lock inspection procedure in
OPERATIONS.md.

Inspect running processes without displaying
potentially sensitive command arguments:

```bash
ps -eo pid,ppid,etime,%cpu,%mem,comm \
    --sort=-etime | head -40
```

Correlate process activity with application
logs and scheduler activity.

Do not terminate a process based solely
on its age or name.

Never delete the lock file to clear
an occupied application lock.

Deleting it can allow different executions
to lock different filesystem objects.

The operating system releases the lock
when the owning process exits.

## 16. Camera connectivity failure

If one camera stops updating:

1. Identify the affected camera.
2. Check whether it remains enabled.
3. Review its recent attempt and success
   timestamps.
4. Check its network connectivity.
5. Check its authorized management interface.
6. Review camera capture errors.
7. Inspect the physical network connection
   and PoE supply if necessary.

Example connectivity test:

```bash
ping -c 5 CAMERA_ADDRESS
```

Replace CAMERA_ADDRESS with the actual
address from the private infrastructure
inventory.

A successful ping confirms that the camera
responded to ICMP during the test.

It does not prove that HTTP authentication,
snapshot retrieval, or image generation
is functioning.

A failed ping alone does not conclusively
establish that the camera is offline.

## 17. Camera HTTP snapshot timeout

The camera capture module retrieves images
using the Amcrest HTTP snapshot interface
and HTTP Digest authentication.

The Phase 6 capture implementation uses:

| Setting | Value |
| --- | --- |
| Connection timeout | 5 seconds |
| Read timeout | 10 seconds |
| Maximum attempts | 3 |
| Retry delay | 2 seconds |

These are request and retry settings,
not a guaranteed total execution deadline.

If repeated HTTP read timeouts occur:

- Check whether the camera responds to ping.
- Check whether live video is available.
- Review whether the management interface
  responds normally.
- Check for overlapping camera requests.
- Review Raspberry Pi resource pressure.
- Compare behavior with the other camera.
- Review camera firmware and uptime.
- Inspect cabling, connectors, and PoE delivery.

Avoid rapid repeated snapshot requests
while investigating intermittent failures.

Do not place camera passwords in shell
arguments or command history.

Use an authorized protected diagnostic
procedure if direct snapshot testing is
necessary.

## 18. Known east camera incident

During Phase 6 live development validation,
the east camera experienced intermittent
HTTP snapshot read timeouts.

The final controlled validation included:

| Camera | Attempts | Successes | Failures |
| --- | --- | --- | --- |
| East | 4 | 2 | 2 |
| North | 4 | 4 | 0 |

The final east camera attempt succeeded
without an additional camera reboot.

Its consecutive failure count returned
to zero.

The historical failure count was retained.

During failed attempts, the redesigned
application preserved previously published
images and continued camera rotation.

The underlying cause remains unresolved.

Potential contributing factors include:

- Camera firmware or internal services.
- Camera hardware.
- Ethernet cables or outdoor connectors.
- PoE delivery.
- Shared network activity.
- Shared Raspberry Pi resource consumption.

Successful ping observations were not
necessarily simultaneous with the HTTP
failures.

Do not treat any candidate cause as
established without additional evidence.

## 19. Camera authentication failure

Authentication failures may result from:

- Incorrect camera username.
- Incorrect camera password.
- Changed camera account permissions.
- Incorrect camera address.
- Camera firmware or authentication changes.

Verify credentials through an authorized
camera management interface.

Compare the intended configuration with
the protected credential inventory.

Do not print the operational camera
configuration to the terminal for sharing.

Do not repeatedly retry known incorrect
credentials.

Credential changes may affect both
development and production.

Coordinate changes across environments.

## 20. Invalid camera image

The capture module validates that the
returned content is a JPEG image with
the expected source dimensions.

Failures may indicate:

- An incomplete HTTP response.
- A non-image response.
- Corrupted JPEG data.
- Unexpected camera snapshot dimensions.
- Changed camera configuration.

Review the capture error and expected
camera source dimensions.

The existing cameras are configured
for 3840 x 2160 source images.

If a replacement camera uses a different
resolution, update its development image
configuration and crop coordinates.

Do not disable image validation merely
to permit an unexpected response.

## 21. Incorrect image appearance

If a published image is current but
its appearance is incorrect, inspect:

- Camera orientation.
- Camera exposure and color settings.
- Configured source dimensions.
- Per-camera crop coordinates.
- Output dimensions.
- JPEG encoding quality.
- Font availability.
- Branding and weather overlay settings.

The existing output format is 1024 x 768.

The existing crop and output aspect
ratios are intentionally preserved for
compatibility with existing consumers.

Color correction and privacy blurring
are planned future enhancements.

They are not implemented in the Phase 6
application.

Test image appearance in development
before changing production configuration.

## 22. Image processing failure

Image processing can fail after a
successful camera capture.

Review:

- Source JPEG validity.
- Expected source dimensions.
- Crop coordinate validity.
- Output image dimensions.
- Font path and file availability.
- Pillow dependency compatibility.
- Available memory.

Use the configuration validation
procedure in CONFIGURATION.md.

Review application logs to distinguish
capture failures from processing failures.

Do not assume that a processing failure
indicates defective camera hardware.

## 23. Weather information unavailable

The redesigned application can continue
processing and publishing camera images
when weather observations are unavailable.

Possible causes include:

- Weather station outage.
- Weather service outage.
- Internet connectivity failure.
- Invalid API credentials.
- Invalid observation data.
- Observations exceeding the allowed age.
- Disabled weather retrieval.

Review application weather messages and
the cached observation timestamp.

The standard weather cache location is:

    runtime/lastWeather.json

Use the cache inspection procedure in
OPERATIONS.md.

Do not print the weather API endpoint.

It may contain authentication information.

## 24. Weather information stale

The default Phase 6 weather configuration
uses:

| Setting | Default |
| --- | --- |
| Fresh observation threshold | 10 minutes |
| Maximum acceptable observation age | 60 minutes |

A valid API observation within the fresh
threshold is normally classified as fresh.

Cached observations and older acceptable
observations are classified as stale.

Observations beyond the maximum permitted
age are rejected.

The application may prefer a newer
valid cached observation over an older
API response.

Check the observation timestamp rather
than the image capture timestamp alone.

Do not increase freshness thresholds
merely to conceal a weather service
problem.

## 25. AWS authentication or authorization failure

Review the configured environment,
AWS profile, region, and bucket.

The development application must use:

- Profile: dogpark-dev
- Region: us-east-2
- Bucket: whitefish-dog-park-cam-dev

Use the AWS identity verification procedure
in OPERATIONS.md.

The development IAM identity explicitly
denies access to the production bucket.

A production access denial using the
development identity is expected.

Do not weaken this protection to resolve
a development publishing problem.

Review the authorized IAM policy and
credential status.

Do not expose AWS access keys or secret
access keys in diagnostic output.

## 26. AWS publishing timeout or service failure

The redesigned AWS publishing module
uses bounded application retry attempts
and increasing delays for retryable errors.

Review:

- Internet connectivity.
- DNS resolution.
- AWS service availability.
- Connection and read timeout errors.
- Retryable AWS error responses.
- Final publishing result.
- S3 object modification timestamps.

A client-side timeout does not prove
that the remote write failed.

The remote service may have completed
a write before the response was lost.

Verify the affected S3 objects before
drawing conclusions about publication.

Do not immediately delete or overwrite
objects to resolve an ambiguous result.

## 27. Partial AWS publication

The redesigned application publishes
the camera-specific image before the
shared current image.

These are separate S3 operations.

They are not an atomic transaction.

If the camera-specific publication
succeeds but the shared publication
fails, the objects may temporarily
represent different captures.

The application can record a
partial_failure status when a required
publication has been confirmed before
a subsequent failure.

Review:

- Confirmed uploaded object names.
- Application publishing errors.
- Camera-specific object metadata.
- Shared current object metadata.
- Persistent camera state.

A later successful execution may update
the shared image with a different camera.

Do not assume that every partial failure
requires manual S3 object replacement.

## 28. Camera rotation appears incorrect

The redesigned application selects
enabled cameras in configuration order.

Rotation is based on the last attempted
camera rather than only the last
successful camera.

A failed attempt therefore does not
prevent progression to the next camera.

Review:

- Configured camera order.
- Enabled and disabled camera entries.
- Last attempted camera.
- Individual camera attempt counters.
- Recent application executions.
- Skipped executions caused by locking.

An unexpected image sequence may result
from failed captures or disabled cameras.

Do not manually reset camera state
merely to change the next selected camera.

## 29. Interrupted application execution

An interrupted execution may leave
a camera attempt recorded as in_progress.

This is also the normal status of
an actively running attempt.

First establish whether the application
is still executing.

The next normal execution under the
application lock recovers unfinished
attempts and records interruption.

An interruption can occur because of:

- Process termination.
- Operating system restart.
- Power interruption.
- Unexpected application termination.

Review logs and system journal records
before initiating another execution.

An interrupted attempt does not necessarily
mean that no external publication occurred.

Verify S3 metadata where relevant.

## 30. Camera state corruption

The redesigned application validates
persistent camera state.

Recognized corrupted state may be
quarantined and replaced during normal
recovery.

The preserved file can provide useful
diagnostic evidence.

Do not immediately delete corrupted
state files.

If an unsupported state version is
encountered, preserve the file and
investigate application compatibility.

Do not assume that an unsupported
version is ordinary corruption.

Rebuilding state may lose historical
attempt and failure information.

It may also affect the initial camera
rotation position.

Review the legacy migration behavior
before deliberately resetting state.

## 31. Runtime file and permission problems

If state persistence or lock creation
fails, inspect:

```bash
cd ~/park-cam-dev

ls -ld . runtime logs

ls -la runtime

df -h /
df -i /
```

Review:

- Available filesystem capacity.
- Available filesystem inodes.
- File and directory ownership.
- File permissions.
- Unexpected directories at file paths.
- Runtime path conflicts.
- Filesystem errors.

Do not recursively change permissions
or ownership as a first response.

Do not use unrestricted permissions
such as chmod 777.

Operational files may contain sensitive
information.

Identify and correct the specific
permission or filesystem problem.

## 32. Unexpected temporary files

The redesigned application creates
temporary files during state and
weather cache persistence.

Recognized orphaned temporary files
are cleaned during normal execution.

An unexpected file may instead be:

- A diagnostic backup.
- A preserved corrupted state file.
- A temporary file belonging to an
  active execution.
- An unrelated operational file.

Inspect the application lock and
running processes before investigating
temporary files.

Do not indiscriminately remove runtime
directory contents.

Preserve files associated with an
unresolved incident.

## 33. Raspberry Pi memory pressure

Inspect system resources:

```bash
free -h

vmstat 1 5

ps -eo pid,ppid,user,%cpu,%mem,rss,comm \
    --sort=-rss | head -20
```

Review available memory, active swapping,
and unexpected resource-intensive processes.

During earlier development work, remote
IDE processes consumed substantial memory
on the Raspberry Pi.

Camera capture reliability improved
after remote IDE sessions were closed.

This observation does not prove a
causal relationship.

Prefer local development on a separate
computer and lightweight SSH for
routine park administration.

Do not terminate unfamiliar processes
without identifying their purpose.

## 34. Raspberry Pi network problems

Inspect the wired Ethernet interface:

```bash
ip -s link show eth0

journalctl -k -b -n 100 --no-pager
```

Review:

- Interface availability.
- Receive and transmit errors.
- Changes in dropped packet counters.
- Network link transitions.
- Relevant kernel messages.

The Raspberry Pi Ethernet interface
does not provide visibility into every
camera-facing switch port.

The existing Ethernet switch is unmanaged.

Healthy Raspberry Pi interface statistics
do not exclude camera cable, connector,
switch port, or PoE problems.

Compare measurements over time.

## 35. Unexpected reboot or power problem

Inspect:

```bash
uptime

journalctl --list-boots

journalctl -b -1 -n 100 --no-pager

vcgencmd measure_temp

vcgencmd get_throttled
```

Review retained journal records for:

- Power-related warnings.
- Storage errors.
- Memory exhaustion.
- Network events.
- Shutdown or reboot activity.
- Watchdog-related evidence.

The previous boot journal may not
contain the final event preceding
an abrupt power interruption.

The absence of a recorded error does
not prove that no error occurred.

A reboot does not automatically
identify its underlying cause.

## 36. Watchdog limitations

The Raspberry Pi hardware watchdog
is configured with a 15-second runtime
watchdog interval.

It can assist recovery from certain
operating system failures.

It does not independently verify:

- Camera snapshot availability.
- Weather API availability.
- AWS publication success.
- Website image freshness.
- Starlink internet availability.
- Application progress.

A responsive operating system may
continue servicing the watchdog even
while the webcam application is failing.

Do not deliberately trigger a watchdog
reboot during routine troubleshooting.

Independent monitoring remains a
planned infrastructure enhancement.

## 37. Controlled recovery actions

Select recovery actions according
to the available evidence.

Possible actions, in increasing
order of disruption, include:

1. Allow the next normal scheduled
   execution to occur.
2. Correct a verified development
   configuration problem.
3. End an unnecessary remote
   development session.
4. Perform an authorized controlled
   development execution.
5. Restart a specifically identified
   failed service.
6. Restart an affected camera.
7. Perform an orderly Raspberry Pi
   restart.
8. Perform a controlled physical
   power restart when other recovery
   methods are unavailable.

This is a decision framework, not
an automatic sequence.

Do not perform every action in order.

A camera restart or Raspberry Pi
restart can interrupt production.

Preserve evidence and obtain the
appropriate authorization before
disruptive actions.

## 38. Recovery verification

After a recovery action, verify:

- Raspberry Pi connectivity.
- Expected scheduler operation.
- Application execution progress.
- Camera capture success.
- Camera rotation.
- Weather status.
- AWS publishing results.
- Published image freshness.
- Image appearance.
- Persistent state consistency.
- Application lock release.
- System resource health.

Verify more than one camera cycle
when investigating intermittent
camera failures.

A single successful capture establishes
recovery at that moment, not long-term
reliability.

Record any unresolved failure patterns.

## 39. Incident record template

Use the following information when
documenting an incident:

| Field | Information |
| --- | --- |
| Incident start | Date, time and timezone |
| Detection method | Website, logs or administrator |
| Environment | Production or development |
| Affected components | Cameras, server or services |
| Original symptom | Observable failure |
| Last known success | Timestamp if available |
| Diagnostic evidence | Relevant observations |
| Recovery actions | Actions and timestamps |
| Verification | Evidence of recovery |
| Root cause | Confirmed, suspected or unknown |
| Follow-up | Remaining investigation |

Preserve relevant diagnostic records
in an authorized protected location.

Do not include operational secrets.

Distinguish confirmed facts from
hypotheses.

## 40. Escalation and unresolved problems

Escalate problems when:

- Production cannot be restored safely.
- Repeated failures remain unexplained.
- Hardware replacement is required.
- Administrative access is unavailable.
- Credential compromise is suspected.
- Filesystem corruption is suspected.
- A proposed change affects public
  website integration.
- Recovery requires changes beyond
  the administrator's authority.

Known outstanding investigations
include intermittent east camera
HTTP timeouts and the earlier
Raspberry Pi connectivity failure.

Telegram failure and recovery notifications are implemented
in the redesigned application.

If an expected notification is missing, verify:

- Notifications are enabled for the intended environment.
- The configured private destination is correct.
- The camera has reached its consecutive failure threshold.
- The persistent notification state and delivery status.
- Internet connectivity and authorized bot access.

A retryable delivery may be retried after its retry delay.
An uncertain delivery is not automatically resent.
Do not reset notification state merely to force another alert.

Do not expose bot tokens or private destination identifiers
when collecting diagnostic information.

Independent external monitoring remains planned and is
required to detect complete application or infrastructure
outages.

Update this guide as new failure
modes and validated recovery
procedures become known.
