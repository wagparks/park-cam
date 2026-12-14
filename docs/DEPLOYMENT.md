# Deployment and Rollback Guide

## 1. Purpose

This guide defines the release, deployment,
validation, and rollback procedures for the
Whitefish Dog Park webcam application.

It is intended for authorized administrators
responsible for production application changes.

The procedures describe the proposed deployment
strategy established during Phase 6.

The initial redesigned production deployment
will occur during Phase 10.

This document does not authorize immediate
production deployment.

## 2. Deployment objectives

A production deployment must:

- Preserve existing operational configuration.
- Protect credentials and private files.
- Preserve a recoverable production baseline.
- Deploy an explicitly approved release.
- Prevent overlapping application executions.
- Maintain existing public image destinations.
- Minimize production interruption.
- Verify application and infrastructure health.
- Provide a practical rollback procedure.
- Record the deployment outcome.

Production reliability takes precedence over
completing a deployment on a particular date.

## 3. Current release baseline

As of December 14, 2026:

| Component | Baseline |
| --- | --- |
| Legacy production branch | northCamera |
| Legacy production HEAD | c4366159aa513e24ae787d4c49bdff9e66cd6215 |
| Legacy production tag | production-2026-12-03 |
| Development branch | develop |
| Development HEAD | be500574fe96cdfb6d9895eafcec94fc08a83782 |
| Phase 6 application commit | 9b4dc72 |
| Phase 8F validated application commit | 387b000 |
| Automated regression tests | 652 passed on MacBook and Raspberry Pi |
| End-to-end integration tests | 42 |
| Scheduled development validation | Both cameras passed under 387b000 |
| Telegram routing validation | Both destinations confirmed; iPhone receipt verified |
| Production Telegram activation | Pending production configuration |
| Production deployment | Pending |

The legacy production HEAD records the December 14 credential
protection checkpoint. The December 3 tag remains a historical
recovery reference. Legacy application source and both cron
schedules were unchanged during the remediation. See the
[security validation record](SECURITY.md#december-14-2026-remediation-checkpoint).

The Phase 6 application baseline is not
necessarily the final production release.

Additional notification and scheduled execution
validation will occur before deployment.

## 4. Release terminology

A development commit represents a recorded
application development state.

A release candidate represents a proposed
production version undergoing validation.

An approved release represents a specific
commit authorized for production deployment.

A release tag identifies a specific release
in Git history.

A rollback baseline represents the application
and operational environment available before
deployment.

A Git tag alone is not a complete operational
backup.

## 5. Deployment prerequisites

Before approving the initial production release:

- Complete Phase 6 documentation and validation.
- Complete Phase 7 notification development.
- Complete Phase 8 scheduled development validation.
- Review outstanding application defects.
- Confirm acceptable camera reliability.
- Confirm production AWS access.
- Verify operational configuration backups.
- Confirm the production Python environment.
- Establish an authorized maintenance window.
- Establish a practical rollback procedure.
- Apply the [Phase 10 exposure and approval criteria](ROADMAP.md#22-phase-10-deployment-readiness)
  before approving cutover with outstanding camera credential exposure.

The unresolved east camera timeout investigation
must be considered during release approval.

An existing hardware issue does not necessarily
prevent deployment, but its impact and associated
risks must be understood and accepted.

## 6. Release candidate validation

Validate the proposed release on the
development computer.

Example commands:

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

Confirm that:

- The intended commit is checked out.
- All required tests pass.
- The working tree is clean.
- Dependencies are consistent.
- Documentation matches the release.
- No operational credentials are tracked.

The required test count may increase after
the Phase 6 baseline.

## 7. Release identification

Record the full Git commit identifier for
the approved release.

Use an annotated release tag according to
the agreed project release naming convention.

Record:

- Release tag.
- Full commit identifier.
- Approval date.
- Administrator.
- Regression test results.
- Live validation results.
- Known limitations.
- Rollback baseline.

Do not deploy an unspecified latest version
of a development branch.

The final production branch and release
tag naming conventions remain to be finalized.

## 8. Production deployment strategy

The proposed initial deployment strategy
uses staged replacement of the production
working directory.

The existing legacy production directory
will be preserved rather than modified
through an in-place Git merge.

This approach reduces the risk of losing
previously tracked operational files.

It also preserves the legacy application,
generated artifacts, and existing Git
working state for rollback.

The exact cutover commands must be reviewed
and validated during Phase 10.

## 9. Deployment directory layout

Existing directories:

    ~/park-cam
    ~/park-cam-dev

Proposed staging directory:

    ~/park-cam-staging/park-cam

Proposed preserved legacy directory:

    ~/park-cam-legacy-DATE

Final production directory:

    ~/park-cam

The staging directory name is intentional.

The application validates the final component
of its resolved application directory.

A production configuration requires an
application directory named park-cam.

Development requires park-cam-dev.

The staging directory is not an independently
authorized production execution environment.

## 10. Deployment workflow

```mermaid
flowchart TD
    A[Approve specific release] --> B[Verify backups]
    B --> C[Prepare staged checkout]
    C --> D[Validate staged configuration]
    D --> E[Suspend affected schedules]
    E --> F[Confirm active executions finished]
    F --> G[Preserve legacy production directory]
    G --> H[Activate approved release]
    H --> I[Prepare final Python environment]
    I --> J[Validate production configuration]
    J --> K[Controlled production execution]
    K --> L{Acceptance checks pass?}
    L -->|No| M[Restore legacy production]
    L -->|Yes| N[Enable production schedule]
    N --> O[Observe scheduled operation]
    O --> P{Stable operation?}
    P -->|No| M
    P -->|Yes| Q[Accept release]
```

The workflow includes explicit validation
and rollback decision points.

Do not proceed through a failed validation
step without resolving the failure.

## 11. Production inventory before deployment

Record the existing production environment
before making changes.

Read-only inspection commands:

```bash
cd ~/park-cam

hostname
date

git branch --show-current
git rev-parse HEAD
git --no-pager status -sb

crontab -l

ls -l ~/snapshot.sh

cat ~/snapshot.sh
```

Review the actual production launcher and
Python interpreter requirements.

Identify any local services, scheduled jobs,
or external consumers that depend on the
existing production directory.

Do not assume that Git contains every
operational component.

## 12. Production backup requirements

Preserve recoverable copies of:

- Complete legacy production working directory.
- Camera configuration and credentials.
- Weather API configuration.
- Legacy camera rotation state.
- Production scheduler configuration.
- Production launcher script.
- Production Python environment information.
- AWS profile and access recovery information.
- Relevant operational logs.
- Current published image metadata.

Where practical, preserve copies of the
currently published production images.

Use protected storage with restricted access.

A backup located only on the same Raspberry Pi
does not provide protection against complete
storage device failure.

## 13. Backup verification

Before cutover, verify:

- Required backup files exist.
- Backup files are readable.
- Backup permissions protect credentials.
- Backup contents correspond to the intended
  production environment.
- The original scheduler configuration is
  recoverable.
- The legacy launcher is recoverable.
- The legacy application can be restored.
- Backup storage has sufficient capacity.

Record backup locations in the protected
operational inventory.

Do not print credential contents during
backup verification.

A complete disaster recovery restoration
exercise remains an outstanding improvement.

## 14. Previously tracked operational files

Historical legacy production commits contain operational
files that are no longer tracked in the redesigned application.
The December 14 legacy production checkpoint also stopped
tracking the weather credential file.

Important examples include:

    .webcamData.json
    .weatherStationData.json
    lastImage.txt

An in-place Git checkout or merge could
remove or replace these files.

Preserve their operational contents before
any production repository changes.

The redesigned application expects local
configuration files that remain excluded
from Git.

Historical repository commits and tags may
still contain operational credentials.

Removing files from the current Git tree
does not remove them from repository history.

Credential rotation and repository history
review require separate security procedures.

## 15. Staged release preparation

Prepare a separate checkout containing
the exact approved release commit.

The proposed staging location is:

    ~/park-cam-staging/park-cam

Verify the staged commit against the
approved release identifier.

Do not copy the entire development working
directory into production.

The development directory may contain:

- Development AWS configuration.
- Development camera state.
- Development weather cache.
- Development logs.
- Development virtual environment.
- Development-only operational artifacts.

Prepare production configuration separately.

Do not execute the application against
production AWS from the staging directory.

## 16. Production application configuration

Prepare config.json using the approved
release configuration template.

The Phase 6 production configuration
requires:

| Setting | Required value |
| --- | --- |
| environment | production |
| aws.bucket | whitefish-dog-park-cam |
| aws.enabled | true |
| aws.profile | Authorized production profile |
| locking.enabled | true |

The production AWS profile must not
be dogpark-dev.

The expected AWS region is us-east-2.

The actual production profile must be
verified before deployment.

Do not assume that the existing legacy
application uses the same named profile
mechanism as the redesigned application.

The final production configuration must
also incorporate any approved Phase 7
notification settings.

## 17. Camera configuration migration

Prepare the production camera configuration
using the approved camera configuration
schema.

Preserve authorized operational camera
addresses and credentials.

Verify:

- Unique camera names.
- Intended camera ordering.
- Enabled camera entries.
- Source image dimensions.
- Crop coordinates.
- Camera-specific S3 object names.
- Valid authentication information.

The Phase 6 application supports
configuration-driven camera rotation.

Do not assume that copying the legacy
camera configuration without review
will satisfy the redesigned schema.

Use the protected operational configuration
and CONFIGURATION.md as references.

## 18. Weather configuration migration

Preserve the authorized weather API
configuration.

The Phase 6 weather configuration uses
the private file:

    .weatherStationData.json

The endpoint setting is:

    dataRequestEndPoint

Verify the required file format and
permissions without exposing its contents.

Review the configured weather timeouts,
retry settings, and observation age limits.

Do not copy development weather cache
data into production as a default action.

Allow the production application to
establish its own cache through normal
execution.

## 19. Camera state migration

The redesigned application maintains
persistent camera state.

The standard state location is:

    runtime/cameraState.json

The legacy rotation file is:

    lastImage.txt

When no redesigned state exists, the
application can use the legacy rotation
file to establish the previous camera
rotation position.

This migration does not reconstruct
historical camera success or failure
statistics.

Preserve the original legacy rotation
file for rollback.

Prepare a separate production copy if
legacy rotation migration is desired.

Do not copy development camera state
into production.

## 20. Production runtime isolation

Production must maintain its own:

- Application lock.
- Camera state.
- Weather cache.
- Application logs.
- Operational configuration.
- Python virtual environment.

Use application-relative runtime paths
unless an approved operational requirement
specifies otherwise.

Review resolved runtime paths after
the final production directory is activated.

Production runtime paths must not point
into the development environment.

Separate application locks do not
coordinate access to shared physical
cameras between environments.

## 21. Python environment preparation

The Phase 6 application was validated
using Python 3.11.

The approved release requirements are
recorded in requirements.txt.

Python virtual environments can contain
absolute interpreter and script paths.

Do not assume that a virtual environment
will remain functional after its parent
directory is moved.

A staging virtual environment may be
used for preliminary validation.

Prepare the final production virtual
environment at its permanent location
after the directory cutover.

Ensure required packages are available
before entering the maintenance window.

## 22. Final Python environment validation

After activating the new production
directory, the intended environment
preparation commands are:

```bash
cd ~/park-cam

python3.11 -m venv .venv
source .venv/bin/activate

python -m pip install -r requirements.txt

python --version
python -m pip check
```

These commands modify the production
Python environment.

They are deployment procedure examples,
not routine diagnostic commands.

Verify the Python interpreter and
package availability before cutover.

Do not reuse a relocated staging virtual
environment without explicit validation.

The final launcher should use the
absolute path to the approved production
Python interpreter.

## 23. Read-only configuration validation

After preparing the production configuration,
validate it without running the application.

Example:

```bash
cd ~/park-cam
source .venv/bin/activate

python - <<'PY'
from pathlib import Path
from applicationConfig import loadValidatedApplicationConfig
from cameraManager import loadCameraConfigurations

config = loadValidatedApplicationConfig()

cameras = loadCameraConfigurations(
    Path.cwd() / ".webcamData.json"
)

assert config["environment"] == "production"
assert config["aws"]["enabled"] is True
assert config["aws"]["bucket"] == "whitefish-dog-park-cam"
assert config["aws"]["profile"] != "dogpark-dev"

print("PASS: Production configuration validated")

for camera in cameras:
    print(
        camera["name"],
        "enabled:",
        camera["enabled"],
        "destination:",
        camera["awsUploadImageName"]
    )
PY
```

This example reflects the Phase 6
configuration interfaces.

Review compatibility with the final
approved release before use.

Configuration validation does not establish
camera connectivity, AWS permissions,
or successful image publication.

## 24. Production AWS verification

Verify the actual authorized production
AWS identity before enabling publication.

Confirm:

- Intended AWS profile.
- Expected AWS account.
- Authorized IAM identity.
- Production bucket.
- Expected AWS region.
- Required object permissions.
- Existing public image accessibility.

Use read-only identity and object
metadata checks before performing
production writes.

Do not use development AWS credentials
for production.

Do not weaken development IAM restrictions
to facilitate production deployment.

Do not modify production bucket policies
as an incidental deployment action.

## 25. Published image compatibility

The redesigned application must preserve
the existing production image destinations:

    images/currentImageEast.jpeg
    images/currentImageNorth.jpeg
    images/currentImage.jpeg

The existing output image format is:

- JPEG.
- Width: 1024 pixels.
- Height: 768 pixels.
- Existing park branding.
- Image capture timestamp.
- Weather overlay when configured.

Verify compatibility with the public
park website and known external consumers.

Do not change public image destinations
during the initial redesigned application
deployment.

## 26. Maintenance window preparation

Before beginning production cutover:

- Confirm deployment authorization.
- Confirm the approved release identifier.
- Verify backup completeness.
- Confirm administrator connectivity.
- Confirm sufficient storage capacity.
- Confirm Python dependency availability.
- Record current public image timestamps.
- Confirm current production health.
- Identify active scheduled jobs.
- Establish rollback decision criteria.

Notify appropriate organizational contacts
when maintenance may affect public
webcam availability.

Avoid beginning a deployment when
remote access is unstable.

## 27. Scheduler suspension

Suspend the affected production schedule
before replacing the application directory.

Preserve the complete existing crontab
and production launcher.

Suspend development scheduled execution
when necessary to prevent competing
physical camera requests.

Do not remove unrelated scheduled jobs.

Do not use crontab removal as a shortcut
for suspending a single application.

Verify that no new affected execution
can begin during the cutover.

The exact scheduler suspension and
restoration commands will be prepared
against the actual Phase 10 configuration.

## 28. Active execution verification

Suspending the scheduler does not
terminate an execution already running.

Confirm that existing production and
development application executions have
finished before replacing directories.

Review:

- Running processes.
- Scheduler activity.
- Application logs where available.
- Application lock status where supported.
- Recent image publication activity.

The legacy application does not necessarily
implement the redesigned application lock.

Do not rely exclusively on the redesigned
lock to establish that legacy production
is inactive.

## 29. Production directory cutover

After confirming scheduler suspension
and execution completion:

1. Preserve the complete existing production
   directory under an approved backup name.
2. Activate the approved staged checkout
   at the permanent production path.
3. Confirm the approved Git commit.
4. Verify local production configuration.
5. Prepare the final Python virtual environment.
6. Validate resolved runtime paths.
7. Verify operational file permissions.
8. Perform read-only configuration validation.
9. Verify production AWS identity.
10. Review readiness for controlled execution.

Do not overwrite an existing rollback
directory.

Do not delete the legacy production
directory during cutover.

The exact filesystem commands must
include checks for unexpected paths
and existing backup directories.

## 30. Production launcher requirements

The redesigned production launcher
should explicitly identify:

- Permanent application directory.
- Approved Python interpreter.
- Application entry point.
- Required execution environment.
- Appropriate diagnostic output handling.

The expected application entry point is:

    genImageToAws.py

The intended Python interpreter location is:

    ~/park-cam/.venv/bin/python

Use the actual absolute interpreter path
in the production launcher.

Do not rely on interactive shell activation,
the current working directory, or an
unspecified default Python interpreter.

Review the final launcher before enabling
scheduled production execution.

## 31. Controlled production execution

A controlled production execution modifies
operational state and can publish public
production images.

It must occur only after configuration,
credentials, and deployment readiness
have been verified.

The intended execution command is:

```bash
cd ~/park-cam

.venv/bin/python genImageToAws.py
result=$?

printf 'Application exit status: %s\n' "$result"
```

The final approved release may require
additional execution considerations.

Allow appropriate spacing between
physical camera requests.

Do not execute repeated rapid captures
merely to accelerate acceptance testing.

Review the result before initiating
another execution.

## 32. Controlled execution acceptance criteria

Verify that:

- The application selects an enabled camera.
- Camera capture succeeds.
- Image processing succeeds.
- Weather behavior matches configuration.
- The camera-specific image is published.
- The shared current image is published.
- The other camera-specific image is preserved.
- Persistent camera state records the result.
- The application lock is released.
- No unexpected temporary files remain.
- System resource consumption is acceptable.
- The public image appearance is correct.

A successful exit status alone is
not sufficient evidence of successful
image publication.

The application may skip execution
when its lock is occupied.

## 33. Scheduled production activation

Enable the approved production schedule
only after controlled execution validation.

The existing production interval is
five minutes.

The final approved schedule must account
for:

- Enabled camera count.
- Expected application duration.
- Retry behavior.
- Shared camera access.
- Development scheduling.
- Notification behavior.
- Operational monitoring.

With two enabled cameras and a five-minute
interval, each camera would normally
be attempted every ten minutes.

Confirm the actual scheduler configuration
after activation.

## 34. Scheduled operation verification

Observe multiple complete camera rotations.

Verify:

- Scheduled execution occurs as expected.
- Both enabled cameras are attempted.
- Successful images reach production S3.
- Public image timestamps advance.
- Camera failure isolation works.
- Application logs remain useful.
- State remains consistent.
- Locking prevents overlapping executions.
- Resource consumption remains acceptable.
- Notification behavior matches the approved
  release configuration.

Do not declare production acceptance
after only one successful execution.

## 35. Post-deployment observation

Continue monitoring after the initial
production acceptance checks.

A proposed initial observation period
is 48 to 72 hours.

The final observation duration should
reflect actual camera reliability,
weather conditions, and operational
requirements.

Review:

- Per-camera success and failure counts.
- Consecutive failures.
- Public image freshness.
- Weather availability.
- AWS publication results.
- Notification behavior.
- Unexpected skipped executions.
- Raspberry Pi resource trends.

Retain the rollback environment throughout
the observation period.

## 36. Rollback decision criteria

Consider rollback when:

- Production configuration cannot be validated.
- Required AWS access cannot be established.
- The application repeatedly fails to start.
- Expected image publication cannot be restored.
- Public image compatibility is broken.
- Persistent state failures prevent operation.
- Resource consumption threatens server stability.
- An unexpected security issue is identified.
- The deployment exceeds the authorized
  maintenance window.

An isolated camera failure does not
automatically require application rollback.

Distinguish existing infrastructure
problems from release regressions.

## 37. Rollback procedure

If rollback is required:

1. Suspend the redesigned production schedule.
2. Confirm active executions have finished.
3. Preserve redesigned application logs and state.
4. Preserve the failed release directory.
5. Restore the legacy production directory
   to its original location.
6. Restore the original launcher and verify the restored
   configuration uses current authorized credentials before
   enabling scheduled execution.
7. Verify the original Python environment.
8. Restore the original scheduler configuration.
9. Verify legacy production execution.
10. Verify public image updates.
11. Record the rollback outcome.

Do not overwrite diagnostic evidence
from the failed release.

Do not restore unrelated scheduler
entries from an obsolete backup.

Exact rollback commands must be
reviewed and rehearsed before the
initial production cutover.

## 38. Rollback limitations

Restoring the legacy production directory
does not automatically restore:

- Previously overwritten S3 objects.
- External service configuration changes.
- Rotated or revoked credentials.
- Camera firmware changes.
- Operating system changes.
- Hardware configuration changes.
- External website changes.

Never restore credential-bearing backups or historical Git
versions unchanged if they contain revoked credentials. Before
running restored code or enabling cron, replace revoked or
superseded secrets with current authorized production credentials.
Use the production Tempest token and restricted production AWS
profile. Keep the deleted AWS root key and obsolete default
profile out of the restored configuration. Verify current camera
authentication, live weather retrieval and publication with the
restricted AWS identity. Apply the same checks to a restored
microSD image and keep restored credential files protected and
outside Git. If the authorized credentials cannot be recovered
and validated, keep the restored schedule suspended.

Production S3 versioning was observed
to be disabled during Phase 6.

Previous object versions must not be
assumed to be recoverable from S3.

Preserve required image copies before
deployment when restoration is important.

Restoring old images may also restore
old capture timestamps.

Verify subsequent normal publication.

## 39. Rollback verification

After rollback, confirm:

- Original production directory restored.
- Expected legacy Git commit present.
- Protected operational configuration uses current authorized credentials.
- Original launcher restored.
- Expected scheduler active.
- Legacy application executes successfully.
- Camera-specific images update.
- Shared image updates.
- Public website displays expected images.
- Raspberry Pi remains healthy.

The legacy implementation may retain
modified or untracked generated files.

Do not discard those files merely to
produce a clean Git status.

## 40. Deployment records

Record the following information:

| Field | Description |
| --- | --- |
| Release | Approved tag and full commit |
| Administrator | Responsible person |
| Start time | Include timezone |
| Previous baseline | Legacy release information |
| Backup | Protected backup reference |
| Configuration | Approved configuration revision |
| Validation | Test and operational results |
| Cutover | Actions and timestamps |
| Acceptance | Approved or rejected |
| Rollback | Actions and outcome if required |
| Follow-up | Outstanding issues |

Do not include authentication secrets
or private credential endpoints.

Preserve records in an authorized
organizational location.

## 41. Legacy environment retention

Retain the legacy production environment
until the redesigned release has completed
its observation period and received
operational acceptance.

The final retention period must be
approved by the responsible administrator.

Review storage capacity and security
requirements.

The legacy directory may contain
historical operational credentials.

Protect it accordingly.

Do not automatically delete the rollback
environment following the first successful
production execution.

## 42. Future release improvements

Future deployment improvements may include:

- Automated release preparation.
- Repeatable configuration validation.
- Dependency package caching.
- Stronger environment isolation.
- Automated acceptance checks.
- Independent production monitoring.
- Tested disaster recovery procedures.
- Dedicated development hardware.
- Improved credential lifecycle management.

These improvements should be evaluated
without unnecessarily complicating
routine volunteer administration.

## 43. Deployment readiness checklist

Before authorizing production deployment:

- [ ] Approved release commit identified.
- [ ] Required regression tests passed.
- [ ] Scheduled development validation completed.
- [ ] Known defects reviewed.
- [ ] Production AWS identity verified.
- [ ] Production configuration prepared.
- [ ] Recoverable backups verified.
- [ ] Final Python environment plan verified.
- [ ] Scheduler suspension procedure reviewed.
- [ ] Active execution verification reviewed.
- [ ] Cutover commands reviewed.
- [ ] Rollback commands reviewed.
- [ ] Public image compatibility confirmed.
- [ ] Maintenance window authorized.
- [ ] Acceptance criteria agreed.
- [ ] Post-deployment monitoring arranged.

This checklist must be updated against
the final approved release.

## 44. Deployment safety principles

- Deploy a specific approved release.
- Preserve operational configuration.
- Protect credentials throughout deployment.
- Avoid in-place changes to legacy production.
- Suspend affected schedules before cutover.
- Confirm active executions have finished.
- Recreate relocated Python environments.
- Validate before publishing production images.
- Preserve existing public image destinations.
- Maintain a recoverable rollback environment.
- Verify scheduled operation after deployment.
- Record deployment and rollback decisions.

The initial redesigned production deployment
remains Phase 10 work.

This guide must be reviewed against the
final release and actual production
environment before execution.
