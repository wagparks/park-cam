# Infrastructure Guide

## 1. Purpose

This document describes the infrastructure supporting
the Whitefish Dog Park webcam system.

It provides a technical inventory and recovery
reference for authorized future maintainers.

Infrastructure information reflects the known
installation as of December 9, 2026.

Distinctions are made between deployed infrastructure,
validated development functionality, and planned
enhancements.

Sensitive operational information is maintained
separately from this repository.

## 2. Infrastructure overview

The webcam system depends on:

- Electrical power at the park.
- Starlink internet service.
- A Starlink router.
- An Ethernet switch with Power over Ethernet.
- Network-connected Amcrest cameras.
- A Raspberry Pi computer.
- A weather station and associated weather API.
- Amazon Web Services.
- Squarespace website hosting.
- Tailscale remote connectivity.
- GitHub source control.

The system is designed to operate without an
administrator being physically present at the park.

## 3. Physical network topology

```mermaid
flowchart TD
    Internet[Internet] --- Starlink[Starlink equipment]
    Starlink --- Router[Starlink router]
    Router --- Switch[TP-Link Ethernet and PoE switch]
    Switch --- East[East Amcrest camera]
    Switch --- North[North Amcrest camera]
    Switch --- Pi[Raspberry Pi 4]
    Router -. Wi-Fi .- Local[Local administrator device]
```

The Raspberry Pi uses a wired Ethernet connection.

The cameras connect through the same Ethernet
switch and receive Power over Ethernet.

The switch provides connectivity to the Starlink
router.

Actual cable routes, switch port assignments,
power connections, and equipment locations
should be recorded in the private infrastructure
inventory.

## 4. Logical service topology

```mermaid
flowchart LR
    Cameras[Park cameras] --> Pi[Raspberry Pi]
    Weather[Weather API] --> Pi
    Pi --> S3[Amazon S3]
    S3 --> Website[Squarespace website]
    GitHub[GitHub] -. Source control .-> Pi
    Admin[Authorized administrator] -. Tailscale .-> Pi
    Pi -. Development alerts .-> Telegram[Telegram]
    Monitor[Planned external monitor] -. Health checks .-> Pi
```

The website retrieves published images from
Amazon S3.

Website visitors do not connect directly to
the Raspberry Pi or cameras.

Previously published images can remain available
during a park internet or equipment outage.

## 5. Hardware inventory

| Component | Known equipment |
| --- | --- |
| Application server | Raspberry Pi 4 Model B Rev 1.2 |
| East camera | Amcrest IP8M-2496EB-28MM |
| North camera | Amcrest IP8M-2496EB-28MM |
| Ethernet switch | TP-Link TL-SG1005P |
| Internet service | Starlink |
| Weather station | Tempest |
| Server storage | SD card |

The Raspberry Pi reports approximately 1.8 GiB
of usable system memory.

Its root filesystem has approximately 29 GB
of total usable capacity.

The exact SD card manufacturer, model, endurance
rating, and nominal capacity require confirmation.

Equipment serial numbers, purchase dates,
warranty details, and replacement history
should be maintained privately.

## 6. Raspberry Pi operating system

The park server runs Raspberry Pi OS Bookworm.

The application has been validated using:

- Python 3.11.2 on the Raspberry Pi.
- Python 3.11.18 on macOS.
- Git 2.39.5 on the Raspberry Pi.

The Raspberry Pi hostname is WAGpark.

Operating system upgrades should be planned
separately from application releases.

A major operating system upgrade requires
compatibility testing and a recoverable backup.

Do not perform an unplanned distribution upgrade
on the operational server.

## 7. Raspberry Pi software requirements

The redesigned application requires:

- Python 3.11.
- Python virtual environment support.
- Git.
- DejaVu Sans fonts.
- Network connectivity.
- Valid camera configuration.
- Valid application configuration.
- AWS credentials when publishing is enabled.
- Weather credentials when retrieval is enabled.

The following packages provide a starting point
for rebuilding a compatible Bookworm system:

```bash
sudo apt update
sudo apt install git python3 python3-venv \
    python3-pip fonts-dejavu-core
```

These commands are installation guidance for
a replacement or authorized maintenance system.

They are not instructions to modify the current
production server during documentation review.

Python dependencies must be installed inside
the application virtual environment.

See requirements.txt for the pinned direct
Python dependency versions.

## 8. Application directories

The Raspberry Pi currently maintains separate
production and development checkouts.

Paths relative to the application user's home
directory:

| Path | Purpose |
| --- | --- |
| park-cam/ | Production application |
| park-cam-dev/ | Development application |
| snapshot.sh | Existing production scheduler script |
| .aws/ | AWS credentials and configuration |

The redesigned application uses the following
checkout-relative paths:

| Path | Purpose |
| --- | --- |
| .venv/ | Python virtual environment |
| config.json | Application configuration |
| .webcamData.json | Camera configuration |
| .weatherStationData.json | Weather API configuration |
| runtime/ | Persistent operational state |
| logs/ | Application logs |

Development and production must maintain
independent configuration, runtime files,
virtual environments, and publishing destinations.

The existing legacy production application
does not yet follow every redesigned convention.

## 9. Source control

The application repository is:

    https://github.com/wagparks/park-cam

Current branch responsibilities:

| Branch | Purpose |
| --- | --- |
| northCamera | Existing production implementation |
| develop | Redesigned application |
| main | Historical initial implementation |

The historical December 3 production recovery baseline is tagged:

    production-2026-12-03

The corresponding commit is:

    14a3bf1

See [Deployment](DEPLOYMENT.md#3-current-release-baseline) for
the current production and development HEADs.

The Phase 6 application validation baseline is:

    9b4dc72

Future production deployment will establish
an updated release and rollback reference.

Do not assume that the default GitHub branch
represents the currently deployed application.

GitHub access must be granted to authorized
maintainers using individual identities.

Operational credentials must not be stored
in the repository.

## 10. Application scheduling

The existing production application is launched
by the application user's cron schedule.

Current production schedule:

```cron
*/5 * * * * /home/bill/snapshot.sh
```

The existing snapshot.sh script changes to the
production checkout and executes genImageToAws.py.

The exact Python interpreter used by the legacy
scheduled execution requires confirmation
before production migration.

The redesigned development application has
been tested through manually initiated executions.

Its unattended schedule will be established
during Phase 8.

Production scheduling changes are reserved
for the controlled deployment process.

Development and production currently share
physical cameras.

Their schedules must be coordinated to reduce
the likelihood of simultaneous camera requests.

## 11. Camera infrastructure

Both existing cameras are Amcrest network
cameras supporting 3840 x 2160 snapshots.

Camera image acquisition uses the Amcrest
HTTP snapshot endpoint:

    /cgi-bin/snapshot.cgi

The application uses HTTP Digest authentication.

Camera credentials and network addresses are
stored in the private camera configuration.

Camera network connectivity alone does not
establish that the HTTP snapshot service
is functioning correctly.

A camera may respond to ping while its
snapshot service experiences timeouts.

The cameras must remain on a protected
local network.

Do not expose their HTTP management or snapshot
interfaces directly to the public internet.

HTTP Digest authentication does not encrypt
the complete HTTP connection.

The existing pavilion mounts limit safe volunteer access for
physical recovery. The proposed spring flagpole installation
should provide safe, repeatable access for authorized camera
maintenance and recovery, including credential rotation and
physical reset when required. Verify the access method before
selecting the mount. See [camera authentication](SECURITY.md#27-camera-authentication)
for the current rotation constraints.

## 12. Ethernet and PoE switch

The TP-Link TL-SG1005P is an unmanaged
Ethernet switch with Power over Ethernet.

It connects the Raspberry Pi, cameras, and
Starlink router.

### Confirmed Ethernet switch port assignments

The following assignments were recorded during the
December 12, 2026 on-site development fault testing.

| Switch port | Connected equipment |
| --- | --- |
| 1 | North Amcrest camera |
| 2 | East Amcrest camera |
| 3 | Not verified |
| 4 | Raspberry Pi |
| 5 | Starlink router |

Port 2 was used for the authorized physical East camera
fault test. The camera connection was subsequently restored
and successful publication was verified.

Do not assume that port 3 is unused. Verify its assignment
before making changes.

Avoid disconnecting the Raspberry Pi or Starlink uplink
during individual camera fault testing. Record subsequent
cabling changes in the infrastructure inventory.

The switch does not provide the detailed
remote port diagnostics available from a
managed Ethernet switch.

Consequently, Raspberry Pi Ethernet statistics
do not establish the condition of every
camera-facing switch port or cable.

When investigating intermittent camera failures,
consider:

- Camera firmware and internal services.
- Ethernet cable condition.
- Outdoor connector condition.
- PoE power delivery.
- Switch port behavior.
- Camera temperature and environmental conditions.

Change one component at a time where practical
and record the result.

## 13. Starlink internet service

Starlink provides internet connectivity for
the park infrastructure.

Internet connectivity is required for:

- Weather API retrieval.
- AWS image publishing.
- Remote administration through Tailscale.
- GitHub access.
- Telegram notifications when enabled.

Local camera capture may remain available
during an internet outage.

The Starlink management application can
provide information about internet service
and connected devices.

A device appearing in the router's connected
device list does not guarantee that its
operating system or application is responsive.

The Starlink account, service plan, equipment
identifiers, and recovery procedures should
be recorded privately.

## 14. Remote administration

The GitHub-authenticated Dog Park tailnet (`wagparks.github`)
and the administrator's Apple-authenticated personal tailnet
are separate. The production Raspberry Pi (`wagpark` in Tailscale)
is the only device registered in the Dog Park tailnet. The Pi
is shared with the authorized administrator through Tailscale
machine sharing. Access over that share is limited to TCP 22
(SSH) and TCP 80 (HTTP). Obsolete personal device registrations
were removed from the Dog Park tailnet.

The Pi retained its Tailscale address. Device key expiry is
disabled for unattended operation. Keep the address and
connection details in the protected infrastructure inventory.

Google Workspace hosts `it@whitefishdogpark.org`, the primary
email for the `wagparks` GitHub account and the verified
Tailscale contact for account changes, configuration issues,
and security issues. GitHub remains the Dog Park tailnet's
authentication provider. Billing contact settings were outside
the migration scope.

Authorized administrators can connect using SSH
without exposing a public SSH port.

Example connection syntax:

```bash
ssh APPLICATION_USER@TAILSCALE_ADDRESS
```

Replace the placeholders with values from
the private infrastructure inventory.

Use the normal macOS Terminal or another
lightweight SSH client for routine remote
administration.

Perform software development and automated
testing on a separate development computer
where practical.

Remote IDEs and terminal agents may introduce
additional processes and memory consumption
on the Raspberry Pi.

Previous observations identified substantial
resource usage during remote IDE sessions.

A causal relationship between remote development
tools and camera timeouts has not been proven.

## 15. Hardware watchdog

The Raspberry Pi hardware watchdog has been
enabled to improve recovery from certain
operating system failures.

Configuration file:

    /etc/systemd/system.conf.d/99-dogpark-watchdog.conf

Current configuration:

```ini
[Manager]
RuntimeWatchdogSec=15s
```

The observed runtime watchdog interval is
15 seconds.

The observed reboot watchdog interval is
10 minutes.

The hardware watchdog device is:

    /dev/watchdog0

Read-only verification commands:

```bash
systemctl show \
    -p RuntimeWatchdogUSec \
    -p RebootWatchdogUSec

sudo wdctl
```

The watchdog is intended to help recover
from failures that prevent the operating
system from servicing it.

It does not guarantee recovery from every
network, camera, application, or hardware failure.

A deliberate watchdog-triggered reboot has
not been performed on the operational server.

## 16. Persistent system logging

Persistent systemd journal logging has been
enabled on the Raspberry Pi.

Configuration file:

    /etc/systemd/journald.conf.d/99-dogpark.conf

Current configuration:

```ini
[Journal]
Storage=persistent
SystemMaxUse=100M
SystemKeepFree=1G
```

Persistent journal directory:

    /var/log/journal

This configuration is intended to preserve
diagnostic information across reboots while
limiting storage consumption.

Read-only verification commands:

```bash
journalctl --disk-usage
journalctl --list-boots
```

System logs and application logs serve
different diagnostic purposes.

The system journal records operating system
and service events.

The redesigned application maintains its own
rotating application log.

## 17. Raspberry Pi health monitoring

Useful read-only diagnostic commands:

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

These commands provide information about:

- Server identity.
- System uptime.
- Memory and swap usage.
- Available storage.
- Processor temperature.
- Power and throttling conditions.
- Ethernet packet statistics.

A throttling value of 0x0 indicates that
none of the conditions represented by the
reported throttling flags are currently
recorded.

Nonzero values require interpretation.

Avoid drawing conclusions from a single
memory, temperature, or network measurement.

Record observations over time when
investigating intermittent failures.

## 18. Amazon Web Services

Amazon S3 stores the images displayed
on the park website.

Current buckets:

| Environment | Bucket |
| --- | --- |
| Production | whitefish-dog-park-cam |
| Development | whitefish-dog-park-cam-dev |

Both buckets are in the us-east-2 region.

The development environment uses a dedicated
AWS profile:

    dogpark-dev

Its IAM permissions permit required operations
against the development bucket and explicitly
deny access to the production bucket.

The development profile must not be used
for production publishing.

Legacy production uses a restricted IAM identity. The AWS root
access key was deleted and the obsolete local default profile
removed on December 14. Reverify the intended production
identity and permissions during cutover preparation. See the
[remediation checkpoint](SECURITY.md#december-14-2026-remediation-checkpoint).

AWS credentials are maintained outside Git.

## 19. S3 image objects

Current image objects:

    images/currentImageEast.jpeg
    images/currentImageNorth.jpeg
    images/currentImage.jpeg

The application replaces these objects as
new images are successfully published.

The production bucket currently permits
public object reads.

The development bucket permits public reads
of the three designated webcam image objects.

Development bucket ownership is configured
with ACLs disabled.

The production bucket uses a different
ownership and access configuration.

Production access policies should be reviewed
during a dedicated security assessment.

Do not modify bucket policies without
understanding the website dependencies.

Public image access does not imply that
publishing credentials should be public.

Neither bucket currently provides an established
historical webcam image archive.

## 20. Weather infrastructure

The application retrieves observations
from the park weather station through
its associated weather API.

The weather station operates independently
of the Python image processing application.

The application stores its weather API
connection information in:

    .weatherStationData.json

The redesigned application maintains a
local weather cache to tolerate temporary
weather service failures.

The weather station account, station identifier,
API access details, equipment configuration,
and power arrangements should be documented
in the private infrastructure inventory.

The exact weather station hardware model
and installation details require confirmation.

## 21. Squarespace website

The public park website is:

    https://www.whitefishdogpark.org

Squarespace hosts the website and manages
the park domain.

The website displays images published
to Amazon S3.

The existing image object names and
1024 x 768 output dimensions are preserved
for compatibility with existing consumers.

The website does not require a local web
server running on the Raspberry Pi.

The redesigned application no longer
includes local web publishing.

Any existing legacy local web services
should be reviewed before being disabled.

A separate development webcam page has
been considered but is not currently
required for application validation.

## 22. Development infrastructure

Normal software development takes place
on a separate macOS computer.

The development environment uses:

- Git.
- Python 3.11.
- A Python virtual environment.
- A local code editor.
- A local terminal.
- Automated tests.
- GitHub synchronization.

Live development validation takes place
on the Raspberry Pi using the separate
park-cam-dev checkout.

This arrangement reduces routine development
resource consumption on the park server.

It does not provide complete isolation
because live development and production
share physical infrastructure.

A dedicated development Raspberry Pi is
a possible future improvement.

## 23. Backup and recovery requirements

GitHub provides source code and documentation
version history.

GitHub is not a complete operational backup.

A recoverable installation also requires:

- Operational application configuration.
- Camera configuration and credentials.
- Weather API configuration.
- Authorized AWS access.
- Tailscale enrollment and recovery information.
- Operating system configuration.
- Scheduler configuration.
- Persistent camera state where practical.
- Hardware and network inventory.
- Administrative account recovery procedures.

Sensitive backups must be encrypted or
otherwise appropriately protected.

Backups must be accessible to authorized
successor maintainers.

A complete tested disaster recovery backup
has not yet been established.

## 24. Raspberry Pi replacement strategy

If the Raspberry Pi or SD card fails:

1. Establish the condition of the existing equipment.
2. Preserve recoverable storage and diagnostic data.
3. Obtain compatible replacement hardware or storage.
4. Install a validated Raspberry Pi OS release.
5. Configure the authorized application account.
6. Install operating system prerequisites.
7. Restore authorized remote administration.
8. Restore the appropriate application release.
9. Create the Python virtual environment.
10. Install the pinned Python dependencies.
11. Restore protected operational configuration.
12. Restore or safely initialize runtime state.
13. Configure persistent system logging.
14. Configure and verify the hardware watchdog.
15. Validate camera and weather connectivity.
16. Verify AWS identity and permissions.
17. Run automated regression tests.
18. Validate live development publishing.
19. Establish the authorized production schedule.
20. Verify website image updates.

This is a recovery outline, not yet a fully
tested bare-metal restoration procedure.

Detailed deployment and rollback instructions
will be maintained separately.

## 25. Private infrastructure inventory

The organization should maintain a protected
inventory containing:

- Equipment models and serial numbers.
- Purchase dates and warranty information.
- Physical equipment locations.
- Power connections.
- Ethernet cable and switch port assignments.
- Local network addresses.
- Tailscale device identities.
- Authorized administrative accounts.
- Service ownership and billing responsibilities.
- Credential storage locations.
- Account recovery procedures.
- Backup locations.
- Equipment replacement history.

Passwords, access keys, API tokens, and recovery
codes must be maintained in an appropriate
protected credential storage system.

The inventory should reference those credentials
rather than duplicate them in ordinary documents.

Do not commit the private inventory to Git.

## 26. Known infrastructure issues

Intermittent east camera HTTP snapshot
timeouts were observed during Phase 6
live development validation.

The north camera completed all four
recorded validation attempts successfully.

The east camera recovered successfully
without an additional reboot during the
final validation sequence.

The underlying cause remains unresolved.

Possible contributing factors include camera
firmware, camera hardware, network cabling,
PoE delivery, and shared server resources.

These are investigation candidates, not
established causes.

The Raspberry Pi also experienced an earlier
connectivity failure requiring a power restart.

The cause of that failure was not established.

Persistent logging and the hardware watchdog
have since been enabled.

## 27. Planned infrastructure improvements

Future improvements under consideration:

- Independent external availability monitoring.
- Remote monitoring from a separate computer.
- Remote power recovery capability.
- Dedicated development hardware.
- Improved backup and disaster recovery procedures.
- Formal infrastructure ownership and handover.
- Periodic dependency and operating system reviews.

Independent monitoring is particularly valuable
because a failed Raspberry Pi or internet
connection may prevent the park application
from sending its own failure notification.

A Docker-based monitor running on a separate
Mac mini is a proposed future implementation.

These improvements are not represented as
currently deployed capabilities.

## 28. Inventory maintenance

Update this document whenever significant
infrastructure changes occur.

Examples include:

- Camera replacement or addition.
- Raspberry Pi replacement.
- Operating system upgrades.
- Network equipment changes.
- AWS bucket or permission changes.
- Scheduler changes.
- Remote administration changes.
- New monitoring capabilities.

Record the date, reason, validation results,
and rollback considerations for significant
operational changes.

Keep sensitive information in the protected
infrastructure inventory.

Maintain this guide alongside the application
source code in GitHub.
