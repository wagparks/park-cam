# Administrator Handover Guide

## 1. Purpose

This guide supports the transfer of administrative
responsibility for the Whitefish Dog Park webcam
system to future authorized volunteers.

It describes the operational responsibilities,
access requirements, technical knowledge,
organizational records, and acceptance checks
associated with a successful handover.

The documented baseline reflects the system
as of December 8, 2026.

## 2. Handover objectives

A successful handover should:

- Maintain uninterrupted public webcam service.
- Preserve organizational control of accounts.
- Protect operational credentials.
- Transfer necessary technical knowledge.
- Establish independent administrator access.
- Preserve recoverable operational backups.
- Identify outstanding maintenance obligations.
- Reduce dependence on individual volunteers.
- Establish clear ongoing responsibility.

The successor should be able to maintain
the system without relying exclusively
on the previous administrator.

## 3. Intended audience

This guide is intended for:

- Dog Park Board members.
- Incoming technical administrators.
- Authorized infrastructure maintainers.
- Application developers.
- Volunteers assisting with technical operations.

Not every Board member requires access
to every technical system.

Administrative access should reflect
assigned responsibilities.

## 4. Organizational responsibility

The Dog Park Board should establish
responsibility for the webcam system
and its supporting services.

Recommended responsibilities include:

- Designating a primary administrator.
- Designating an authorized backup administrator.
- Approving significant operational changes.
- Maintaining organizational account recovery.
- Reviewing recurring service expenses.
- Establishing incident escalation arrangements.
- Reviewing visitor privacy requirements.

These responsibilities are proposed.

They do not represent a formally adopted
Board policy unless separately approved.

## 5. System overview

The webcam system includes:

- Two Amcrest network cameras.
- A Raspberry Pi application server.
- An Ethernet and PoE network switch.
- Starlink internet connectivity.
- A weather station and weather API.
- AWS S3 image storage.
- A Squarespace public website.
- GitHub source code management.
- Tailscale remote administration.

The redesigned application implements Telegram failure and
recovery notifications. Independent external monitoring
remains a planned addition.

The public website displays images
published by the Raspberry Pi to AWS S3.

Refer to ARCHITECTURE.md and INFRASTRUCTURE.md
for detailed technical descriptions.

## 6. Current implementation status

As of December 12, 2026:

| Component | Status |
| --- | --- |
| Legacy production application | Operational |
| Redesigned application | Development |
| Automated regression tests | 652 passed on MacBook and Raspberry Pi |
| End-to-end integration tests | 42 passing |
| Live development validation | Completed |
| Telegram notifications | Both destination deliveries validated; production activation pending |
| Scheduled development execution | Operational |
| Redesigned production deployment | Pending |
| Independent external monitoring | Planned |

The legacy production application remains
the active public image publishing system.

The successor must verify the actual
deployed release at the time of handover.

Do not assume that this historical baseline
describes the current production release.

## 7. Documentation reading order

Recommended reading order:

1. README.md
2. ARCHITECTURE.md
3. INFRASTRUCTURE.md
4. OPERATIONS.md
5. TROUBLESHOOTING.md
6. CONFIGURATION.md
7. SECURITY.md
8. DEPLOYMENT.md
9. ROADMAP.md

Board members may primarily need the
overview, operational responsibilities,
service inventory, and security guidance.

Technical administrators should become
familiar with the complete documentation.

Application developers should additionally
review the source code and automated tests.

## 8. Administrative roles

| Role | Recommended responsibility |
| --- | --- |
| Board representative | Governance and authorization |
| Primary administrator | Technical operations |
| Backup administrator | Continuity and emergency access |
| Application developer | Source code and testing |
| Website administrator | Public website integration |
| Financial administrator | Service billing and renewals |

One authorized person may perform
multiple roles.

Maintain a protected record identifying
the actual assigned individuals.

## 9. Handover workflow

```mermaid
flowchart TD
    A[Board authorizes successor] --> B[Review system inventory]
    B --> C[Establish individual access]
    C --> D[Review credentials and recovery]
    D --> E[Review operational documentation]
    E --> F[Perform supervised operations]
    F --> G[Verify independent access]
    G --> H[Verify backup recovery]
    H --> I{Acceptance checks pass?}
    I -->|No| J[Resolve outstanding gaps]
    J --> C
    I -->|Yes| K[Record responsibility transfer]
    K --> L[Review previous administrator access]
    L --> M[Confirm continued operation]
```

Do not remove the previous administrator's
necessary access before successor access
has been independently verified.

An active security incident may require
immediate access revocation instead.

## 10. Account and service inventory

Maintain a protected inventory of the
following accounts and services:

| Service | Administrative purpose |
| --- | --- |
| GitHub | Source code and release management |
| AWS | Image storage and publishing |
| Starlink | Internet connectivity |
| Tailscale | Remote infrastructure access |
| Raspberry Pi | Application execution |
| Amcrest | Camera administration |
| Weather service | Weather observations and API |
| Squarespace | Public website and domain |
| Google Workspace | Organizational email |
| Telegram | Camera failure and recovery notifications |
| External monitor | Planned independent monitoring |

Actual account owners, recovery methods,
billing contacts, and administrative
permissions require verification.

Do not store authentication secrets
in this document.

## 11. Protected administrative inventory

For each service, maintain:

- Service name.
- Administrative portal.
- Organizational account owner.
- Authorized administrators.
- Assigned operational responsibility.
- Credential storage reference.
- Multifactor authentication arrangement.
- Account recovery procedure.
- Billing responsibility.
- Renewal or expiration information.
- Last access verification date.
- Outstanding maintenance issues.

Store this inventory in an approved
restricted organizational location.

The credential storage reference should
identify where authorized credentials
can be retrieved, not reproduce them.

## 12. Organizational account ownership

Where practical, organizational services
should remain under Dog Park control.

Prefer individual authorized administrator
accounts over shared personal logins.

Review whether account recovery depends
on a volunteer's personal:

- Email account.
- Telephone number.
- Authentication device.
- Password manager.
- Payment method.
- Computer or mobile device.

Establish appropriate organizational
recovery arrangements.

The current primary IT administrator remains responsible for
access and recovery. A backup administrator has yet to be
identified. The Board is expected to designate a second
authorized administrator in the future. The designation is
deferred and deployment can proceed independently.

| Service | Current arrangement | Handover work |
| --- | --- | --- |
| Google Workspace | Dog Park IT mailbox at `it@whitefishdogpark.org` | Establish a second authorized administrator |
| GitHub | Dedicated `wagparks` user account with 2FA and verified recovery | Revisit a GitHub Organization with two owners after production stabilizes |
| Tailscale | GitHub-authenticated Dog Park tailnet owner | Establish a second authorized administrator |
| Telegram | Dedicated Dog Park account and bot | Establish an additional group administrator and secure account recovery |
| AWS | Existing Dog Park account | Establish independent emergency administrative access |
| Credential storage | Primary administrator's personal 1Password vault | Establish protected, Board-controlled storage and recovery |
| Raspberry Pi | Primary administrator's authorized SSH access | Document and verify an emergency access procedure |

Several services currently depend on the primary administrator
and their personal vault for administration or recovery. Use
individual credentials for future administrators where supported.
Record recovery procedures and protected storage locations in the
private inventory. Verify recovery access before removing an
existing method.

## 13. Credential transfer

Transfer necessary access through
authorized account administration
and protected credential storage.

Do not send passwords, access keys,
private keys, or recovery codes through
ordinary email or public documentation.

The successor should establish individual
credentials where supported.

Shared application credentials may need
to be rotated following the transfer.

Refer to SECURITY.md for credential
management and rotation requirements.

## 14. Multifactor authentication

Review multifactor authentication for
each administrative service.

Confirm that:

- Authorized administrators can authenticate.
- Recovery methods remain accessible.
- Recovery codes are securely maintained.
- Obsolete authentication devices are removed.
- Account recovery does not depend solely
  on the departing administrator.

Never place recovery codes in the
source repository.

## 15. GitHub administration

The webcam source repository is:

    git@github.com:wagparks/park-cam.git

The Phase 6 development branch is:

    develop

The legacy production branch is:

    northCamera

The legacy production recovery tag is:

    production-2026-12-03

The successor should verify:

- Repository ownership and visibility.
- Individual contributor access.
- Administrative permissions.
- SSH authentication.
- Branch and release conventions.
- Current production release.
- Outstanding development work.
- Historical credential remediation status.

Use the GitHub username `wagparks` for administrative sign-in.
The account's primary email is `it@whitefishdogpark.org`, with
`wagparks@gmail.com` retained as the verified backup. GitHub
2FA uses a TOTP stored with the login in the primary
administrator's private 1Password vault. Recovery codes are
kept in protected storage outside Git. Verify recovery access
through the private inventory during handover.

Do not transfer personal GitHub passwords.

## 16. AWS administration

The webcam application uses AWS S3.

The documented publishing destinations are:

| Environment | Bucket |
| --- | --- |
| Production | whitefish-dog-park-cam |
| Development | whitefish-dog-park-cam-dev |

The documented AWS region is us-east-2.

The successor should understand:

- AWS account ownership.
- Billing administration.
- IAM application identities.
- Development and production separation.
- Public image access requirements.
- Credential rotation procedures.
- S3 storage and retention settings.
- Relevant security monitoring.

The development identity uses the
dogpark-dev AWS profile.

The production identity and its
permissions require verification.

Do not use root credentials for
routine image publication.

## 17. Starlink administration

Starlink provides internet connectivity
for the park infrastructure.

The successor should obtain authorized
access to the service administration.

Review:

- Account ownership.
- Service subscription.
- Billing arrangements.
- Router administration.
- Equipment status.
- Network configuration.
- Service interruption procedures.
- Physical equipment location.

Document how internet service can
be restored if remote access is lost.

Do not assume that restarting the
Raspberry Pi resolves a Starlink outage.

## 18. Tailscale administration

Tailscale provides remote access to the park Raspberry Pi.
Sign in with GitHub as `wagparks` to administer `wagparks.github`.
The Dog Park IT mailbox receives verified notices for account
changes, configuration issues, and security issues. Review the
restricted Pi machine share during any administrator handover.

The successor should establish individual
authorized access and verify connectivity
from outside the park network.

Review:

- Tailnet ownership.
- Administrative permissions.
- Authorized devices.
- Access policies.
- Device expiration settings.
- Recovery arrangements.
- Removal of obsolete access.

Maintain private device addresses
in the protected infrastructure inventory.

Verify an alternative administration
path before changing access policies.

## 19. Raspberry Pi administration

The Raspberry Pi hosts the webcam
application and its scheduled execution.

The documented hardware is a
Raspberry Pi 4 Model B.

The documented operating system
is Raspberry Pi OS Bookworm.

The successor should understand:

- Physical equipment location.
- Authorized SSH access.
- Operating system account management.
- Storage device configuration.
- Application directories.
- Python environments.
- Scheduled execution.
- Application logs.
- Persistent system journal.
- Hardware watchdog configuration.
- Backup and recovery procedures.

Verify the actual hardware and
operating system at handover.

## 20. Remote administration verification

The successor should demonstrate
independent authorized SSH access.

Use an approved terminal application
and the protected connection details.

Routine administration should avoid
unnecessary resource consumption on
the Raspberry Pi.

Remote development tools may install
or run additional server-side processes.

Review their resource requirements
before using them on production hardware.

The exact relationship between previous
remote development activity and camera
timeouts has not been established.

## 21. Camera administration

The documented cameras are:

- East camera.
- North camera.

Both were identified as Amcrest
IP8M-2496EB-28MM network cameras.

The successor should understand:

- Physical camera locations.
- Network connectivity.
- PoE power arrangements.
- Authorized administrative access.
- Snapshot retrieval configuration.
- Camera authentication.
- Firmware maintenance.
- Camera replacement procedures.
- Camera-specific image destinations.

The east camera has exhibited
intermittent HTTP snapshot timeouts.

The underlying cause remains unresolved
at the Phase 6 baseline.

## 22. Weather station administration

The webcam application retrieves
weather observations through an API.

The successor should verify:

- Weather station ownership.
- Physical equipment details.
- Service account administration.
- API access.
- Authentication recovery.
- Observation availability.
- Credential rotation requirements.

The exact weather station hardware
inventory requires confirmation.

The application uses a private
weather configuration file.

Do not expose the credential-bearing
weather API endpoint.

## 23. Squarespace administration

Squarespace hosts the public
Whitefish Dog Park website.

The successor should understand:

- Website administration.
- Domain management.
- Subscription and billing arrangements.
- Webcam page configuration.
- External AWS image references.
- Website publishing procedures.
- Public image verification.

The redesigned application is intended
to preserve existing public image URLs.

Website changes are not required merely
to replace the image publishing application
when existing interfaces remain compatible.

The proposed development webcam page
has not been established as a requirement
for initial production deployment.

## 24. Google Workspace administration

Google Workspace supports organizational
email using the Dog Park domain.

Review:

- Administrative account ownership.
- Authorized administrators.
- Domain verification.
- Organizational mailboxes.
- Recovery arrangements.
- Billing and subscription status.
- Appropriate notification addresses.

Organizational email may support account
recovery and operational communications.

The webcam application does not currently
depend on Google Workspace for image
capture or publication.

## 25. Telegram administration

Telegram notifications are implemented in the redesigned
application. The Dog Park maintains a dedicated account,
bot, and separate private development and production groups.

On December 12, 2026, isolated routing tests using application
commit 387b000 confirmed delivery to both configured destinations.
The administrator confirmed receipt of both messages on the iPhone.
The tests did not modify camera state, AWS objects, or the legacy
production application.

The production configuration must still be installed and verified
during the redesigned application deployment.

The successor should understand:

- Bot ownership.
- Bot token protection.
- Authorized notification recipients.
- Development notification separation.
- Production alert configuration.
- Alert deduplication behavior.
- Credential replacement procedures.
- Notification failure handling.

Development notification delivery has been validated.
Production activation remains a separate deployment decision.

Verify the intended group, protect credentials, and confirm
notification receipt following authorized configuration changes.

Telegram delivery is not required for successful image
publication. Independent monitoring is still needed for
complete application or infrastructure outages.

## 26. Independent monitoring administration

A future independent monitoring
application is proposed.

The initial proposal uses a Docker
container on a personally owned Mac mini.

Its intended responsibilities include:

- Remote connectivity monitoring.
- Raspberry Pi availability checks.
- Camera availability checks where practical.
- Public image freshness monitoring.
- Operational alert delivery.

The monitor has not been implemented
at the Phase 6 baseline.

Before relying on it operationally,
establish a migration and recovery plan
that does not depend permanently on
one volunteer's personal computer.

## 27. Organizational and personal equipment

Distinguish organizational infrastructure
from personally owned development
and monitoring equipment.

The protected equipment inventory
should record:

- Equipment description.
- Physical location.
- Ownership.
- Purchase or replacement information.
- Administrative responsibility.
- Backup arrangements.
- Relevant warranty information.

Personal development computers should
not be the sole repository of essential
organizational configuration or records.

The spare Raspberry Pi proposed for
development or deployment rehearsal
is not part of the established park
production infrastructure.

## 28. Financial and subscription responsibilities

Maintain an organizational inventory
of recurring technical expenses.

Review applicable charges for:

- Starlink internet service.
- AWS usage.
- Squarespace website hosting.
- Domain registration.
- Google Workspace.
- Weather service subscriptions.
- Tailscale subscriptions, if applicable.
- Backup and credential storage services.

Record the actual billing frequency,
payment responsibility, and renewal dates.

Do not assume that a service is free
or paid based solely on this guide.

Actual costs and subscription terms
require verification.

## 29. Application configuration handover

The successor must obtain authorized
access to the required private
application configuration.

Important files include:

    config.json
    .webcamData.json
    .weatherStationData.json

Review the configuration requirements
for the actual deployed release.

The tracked configuration templates
describe the expected structure but
do not contain operational credentials.

Do not substitute example credentials
for production configuration.

Refer to CONFIGURATION.md.

## 30. Application directory handover

The documented Raspberry Pi directories are:

    ~/park-cam
    ~/park-cam-dev

The first is the production directory.

The second is the development directory.

The documented MacBook development
directory is:

    ~/Developer/park-cam-dev

These paths describe the Phase 6
administrative arrangement.

Future administrators may use different
development computers.

The application environment validation
requires the appropriate production
or development directory name.

Review resolved runtime paths before
changing the application layout.

## 31. Scheduled execution handover

The legacy production application
uses a five-minute cron schedule.

The documented launcher is:

    ~/snapshot.sh

The redesigned application entry point is:

    genImageToAws.py

The successor should verify:

- Actual production scheduler.
- Active execution interval.
- Launcher contents.
- Python interpreter.
- Application working directory.
- Runtime isolation.
- Logging configuration.
- Overlapping execution protection.

The redesigned production scheduler
and launcher remain Phase 10 work.

## 32. Routine operational responsibilities

Recommended operational activities include:

- Verify public webcam image freshness.
- Review both camera-specific images.
- Review weather overlay availability.
- Investigate repeated camera failures.
- Review application logs and state.
- Review Raspberry Pi resource consumption.
- Review storage capacity.
- Confirm remote access availability.
- Review outstanding maintenance work.

Refer to OPERATIONS.md for procedures
and recommended review intervals.

The Board should approve an appropriate
operational responsibility arrangement.

## 33. Routine health inspection

An authorized administrator can perform
basic read-only Raspberry Pi checks.

Example:

```bash
hostname
date
uptime
free -h
df -h /
vcgencmd measure_temp
vcgencmd get_throttled
```

Review the results against the current
operational baseline.

These checks do not establish that
camera capture or AWS publication
is functioning correctly.

Verify public image freshness separately.

## 34. Incident management handover

The successor should understand how
to distinguish failures involving:

- Internet connectivity.
- Remote administrative access.
- Raspberry Pi availability.
- Camera connectivity.
- Camera HTTP snapshot retrieval.
- Weather API availability.
- Image processing.
- AWS publication.
- Website image display.

Refer to TROUBLESHOOTING.md.

Preserve relevant diagnostic evidence
before making unnecessary changes.

Avoid indiscriminate restarts or
simultaneous configuration changes.

## 35. Development environment handover

The successor should be able to
establish an independent development
environment from the repository.

The Phase 6 baseline uses Python 3.11.

Direct dependencies are recorded in
requirements.txt.

Development should use isolated
configuration and AWS credentials.

Do not copy production credentials
to a development computer merely
to run automated tests.

Review ARCHITECTURE.md and
CONFIGURATION.md before development.

## 36. Development validation

From an established development
checkout with its virtual environment:

```bash
cd ~/Developer/park-cam-dev
source .venv/bin/activate

git branch --show-current
git rev-parse HEAD
git --no-pager status -sb

python --version
python -m pip check
python -m unittest discover -s tests -q
```

The successor should understand
the expected release baseline and
regression test results.

The Phase 6 baseline contains
626 automated regression tests.

The expected count may increase
as development continues.

## 37. Release management handover

The successor should understand:

- Development branch management.
- Release candidate validation.
- Approved release identification.
- Production backup requirements.
- Maintenance window preparation.
- Controlled deployment.
- Scheduled operation verification.
- Rollback decision criteria.
- Release documentation.

Refer to DEPLOYMENT.md.

Do not perform a production deployment
merely to demonstrate handover readiness.

A controlled rehearsal using isolated
equipment is preferable.

## 38. Backup inventory

Maintain protected recoverable copies
of essential operational assets.

The inventory should include:

- Source repository and release references.
- Private application configuration.
- Camera and weather access arrangements.
- Production launcher.
- Scheduler configuration.
- Python environment requirements.
- Infrastructure configuration.
- Administrative recovery information.
- Relevant operational records.

Git alone is not a complete operational
backup because private configuration
and runtime data are excluded.

Maintain appropriate off-device copies.

## 39. Backup restoration verification

The successor should understand
how to recover from:

- Raspberry Pi storage failure.
- Accidental configuration loss.
- Application deployment failure.
- Loss of an administrative device.
- Credential revocation.
- Loss of remote connectivity.

Where practical, rehearse restoration
using isolated equipment and synthetic
or appropriately protected configuration.

Do not allow a recovery rehearsal to
publish unintended production images.

A complete disaster recovery restoration
exercise remains outstanding.

## 40. Known outstanding issues

Review the following Phase 6 issues:

| Issue | Status |
| --- | --- |
| East camera HTTP timeouts | Cause unresolved |
| Historical Git credentials | Remediation pending |
| Production IAM permissions | Review pending |
| Repository ownership and visibility | Verification pending |
| Dependency vulnerabilities | Review pending |
| Off-device recovery backups | Verification pending |
| Complete restoration rehearsal | Pending |
| Telegram notifications | Both destination deliveries validated; production activation pending |
| Scheduled development validation | Phase 8F validated |
| Redesigned production deployment | Phase 10 |
| Visitor privacy improvements | Future development |
| Nighttime image handling | Future development |
| Independent external monitoring | Future development |

Update the issue inventory before
each administrator handover.

Do not assume that every historical
issue remains unresolved indefinitely.

## 41. Supervised operational demonstration

The incoming administrator should
demonstrate the ability to:

1. Locate the current documentation.
2. Identify the deployed application release.
3. Access the Raspberry Pi independently.
4. Inspect basic server health.
5. Identify the production scheduler.
6. Verify both public camera images.
7. Identify the appropriate AWS environment.
8. Review application diagnostics.
9. Explain the rollback procedure.
10. Identify security escalation contacts.

Avoid unnecessary production writes
during the demonstration.

Use development or isolated equipment
for modification and recovery exercises.

## 42. Handover acceptance checklist

- [ ] Board authorization established.
- [ ] Primary administrator identified.
- [ ] Backup administrator identified.
- [ ] Organizational account inventory reviewed.
- [ ] Individual administrator access established.
- [ ] Account recovery arrangements verified.
- [ ] Multifactor authentication reviewed.
- [ ] Raspberry Pi access verified.
- [ ] GitHub access verified.
- [ ] AWS access verified.
- [ ] Camera administration access verified.
- [ ] Weather service access verified.
- [ ] Starlink administration access verified.
- [ ] Tailscale access verified.
- [ ] Squarespace access verified.
- [ ] Google Workspace access reviewed.
- [ ] Notification access reviewed if applicable.
- [ ] Billing responsibilities established.
- [ ] Operational documentation reviewed.
- [ ] Protected configuration accessible.
- [ ] Recovery backups verified.
- [ ] Restoration procedures reviewed.
- [ ] Outstanding issues acknowledged.
- [ ] Public webcam operation verified.
- [ ] Previous administrator access reviewed.
- [ ] Responsibility transfer recorded.

Record exceptions and agreed follow-up
actions rather than marking incomplete
requirements as completed.

## 43. Previous administrator access

After successor access is verified,
review the previous administrator's
remaining permissions.

Depending on organizational requirements:

- Remove obsolete individual access.
- Retain approved advisory access.
- Revoke obsolete SSH keys.
- Remove obsolete remote access devices.
- Rotate shared credentials where appropriate.
- Review account recovery methods.
- Review retained private configuration copies.

Do not delete organizational assets
or necessary recovery records.

Verify continued system operation
after access changes.

## 44. Emergency administrator succession

An emergency handover may occur
without the previous administrator
being available.

Maintain sufficient organizational
records and recovery arrangements
to support this situation.

The backup administrator should have
an established method of obtaining
authorized access.

Avoid depending on a single personal
device or individual recovery account.

Record any emergency access changes
and subsequent security review.

## 45. Handover record

Maintain an authorized record containing:

| Field | Description |
| --- | --- |
| Transfer date | Effective responsibility date |
| Authorization | Board or designated authority |
| Previous administrator | Outgoing responsible person |
| Successor | Incoming responsible person |
| Backup administrator | Continuity responsibility |
| Production release | Verified deployed version |
| Access verification | Completed service checks |
| Backup verification | Protected recovery reference |
| Outstanding issues | Accepted limitations |
| Follow-up | Assigned actions and owners |
| Acceptance | Recorded approval |

Do not include authentication secrets
in the handover record.

Store the completed record in an
approved organizational location.

## 46. Periodic continuity review

Recommended continuity reviews include:

- Quarterly review of administrative access.
- Annual review of organizational ownership.
- Annual review of recovery arrangements.
- Review following administrator changes.
- Review following significant releases.
- Review following infrastructure changes.

These intervals are recommendations,
not established Board policy.

Update the documentation and protected
inventory when responsibilities change.

## 47. Handover principles

- Preserve organizational ownership.
- Establish independent authorized access.
- Protect credentials and recovery information.
- Maintain accurate technical documentation.
- Distinguish production from development.
- Maintain recoverable off-device backups.
- Transfer operational knowledge.
- Record unresolved issues.
- Avoid unnecessary production disruption.
- Review obsolete administrative access.
- Verify continued public webcam operation.

A successful handover is demonstrated
by the successor's ability to operate
and recover the system independently.

Documentation alone does not establish
that administrative succession is complete.
