# Security Guide

## 1. Purpose

This guide describes security requirements,
existing protections, administrative practices,
and outstanding security improvements for the
Whitefish Dog Park webcam system.

It is intended for authorized administrators
and application developers.

The security baseline reflects observations
made through December 8, 2026.

This document does not contain operational
authentication secrets.

## 2. Security objectives

The system should:

- Protect authentication credentials.
- Restrict administrative access.
- Separate development and production access.
- Prevent unauthorized production publication.
- Preserve public website availability.
- Protect operational configuration.
- Support accountable administration.
- Maintain recoverable operational backups.
- Support administrator succession.
- Respect the privacy of park visitors.

Security controls should remain practical
for a volunteer-maintained organization.

## 3. Security boundaries

The webcam system includes several distinct
security boundaries:

- Physical equipment at the park.
- Local park network.
- Raspberry Pi operating system.
- Tailscale remote access.
- GitHub source repository.
- AWS identities and storage.
- Camera administration interfaces.
- Weather service authentication.
- Squarespace website administration.
- Organizational email administration.
- Future notification and monitoring services.

A protection implemented in one subsystem
does not automatically protect another.

## 4. Security baseline

| Control | Phase 6 status |
| --- | --- |
| Private configuration excluded from Git | Verified |
| Development AWS identity separation | Verified |
| Development production-bucket denial | Verified |
| Application environment validation | Implemented |
| Camera configuration validation | Implemented |
| Application locking | Implemented |
| Restricted runtime file creation | Implemented |
| Historical credential remediation | Pending |
| Production IAM review | Pending |
| Dependency security review | Pending |
| Complete disaster recovery testing | Pending |
| Telegram credential management | Private configuration implemented; organizational recovery pending |
| Independent external monitoring | Planned |

The Phase 6 validation is not a comprehensive
security audit or penetration test.

## 5. Sensitive information

Treat the following information as sensitive:

- Camera usernames and passwords.
- AWS access keys and secret access keys.
- Weather API authentication tokens.
- Credential-bearing API endpoints.
- SSH private keys.
- Tailscale enrollment credentials.
- Telegram bot tokens.
- Administrative recovery codes.
- Organizational account passwords.
- Protected backup contents.
- Private infrastructure access information.

Operational logs and diagnostic records
may also contain sensitive information.

Do not assume that information is safe
to publish merely because it is not
explicitly labeled as a password.

## 6. Credential storage

Maintain operational credentials in an
approved protected storage system.

The organization should establish a
credential management arrangement that
supports authorized successor access.

Avoid storing credentials in:

- Git repositories.
- Public documentation.
- Unprotected spreadsheets.
- Ordinary email messages.
- Shared terminal transcripts.
- Shell command arguments.
- Unprotected screenshots.
- Public issue trackers.

Credential recovery information must
remain accessible to authorized personnel
without depending exclusively on one
volunteer's personal account.

## 7. Private application configuration

The redesigned application uses local
configuration files:

    config.json
    .webcamData.json
    .weatherStationData.json

These files are excluded from Git.

The camera configuration contains
operational authentication information.

The weather configuration may contain
an authentication-bearing endpoint.

The application configuration contains
environment-specific operational settings.

Treat all three files as protected
operational configuration.

Do not copy private configuration into
documentation or automated test fixtures.

## 8. Configuration templates

The repository contains tracked examples:

    config.example.json
    .webcamData.example.json

The camera template uses placeholder
credentials and documentation-only
IP addresses.

Templates describe the expected
configuration structure.

They must not contain actual operational
credentials.

Review template changes before committing
them to the repository.

## 9. Git exclusion protections

The current repository excludes:

- Local configuration files.
- Python virtual environments.
- Runtime data.
- Application logs.
- Generated webcam images.
- Legacy rotation state.
- Environment files matching .env.

Git exclusions reduce the risk of
accidental commits.

They do not encrypt files, restrict
filesystem access, or remove previously
tracked content.

A force-add operation can bypass
normal Git exclusions.

Review staged changes before every
commit involving configuration or
operational files.

## 10. Git protection verification

The following read-only example verifies
important Git exclusions:

```bash
cd ~/Developer/park-cam-dev

for path in \
    config.json \
    .webcamData.json \
    .weatherStationData.json \
    lastImage.txt \
    .venv/ \
    runtime/ \
    logs/
do
    if git check-ignore -q "$path"; then
        printf 'PASS: Ignored: %s\n' "$path"
    else
        printf 'FAIL: Not ignored: %s\n' "$path"
    fi
done
```

Also inspect the currently tracked
file inventory:

```bash
git ls-files
git diff --cached --name-only
```

A successful exclusion check does not
establish that a file was never tracked
in historical commits.

## 11. Historical credential exposure

The Phase 6 security inventory identified
the following historical file presence:

| File | Historical commits |
| --- | --- |
| .webcamData.json | 5 |
| .weatherStationData.json | 2 |
| lastImage.txt | 3 |
| config.json | 0 |

These counts reflect locally available
Git references during the December 8,
2026 inventory.

The camera and weather configuration files remain in historical
legacy commits, including the December 3 recovery tag. The
December 14 legacy production checkpoint removed the weather
credential file from the tracked tree and excluded it from Git.
The historical camera credentials still require remediation.

They are absent from the current
development application tree.

Treat credentials previously committed
to Git as potentially exposed.

The inventory does not establish whether
an unauthorized person accessed them.

## 12. Historical credential remediation

Historical credential remediation should
include:

1. Verify repository visibility and access.
2. Identify affected authentication systems.
3. Assess whether affected credentials
   remain valid.
4. Prepare replacement credentials.
5. Coordinate configuration changes.
6. Verify continued authorized operation.
7. Revoke superseded credentials.
8. Review repository history remediation.
9. Document the remediation outcome.

Prioritize credential rotation and
revocation over history rewriting.

Removing a credential from Git history
does not invalidate the credential.

Do not delay urgent remediation when
there is evidence of active compromise.

Coordinate changes to avoid unnecessary
production interruption.

### December 14, 2026 remediation checkpoint

Production publishing moved from an AWS root access key to a
restricted production IAM user. The root access key was
permanently deleted in AWS and the obsolete default profile
was removed from the Pi's local AWS credentials. Both restricted
IAM identities authenticated successfully after cleanup, and
both environments continued scheduled S3 publication.

Production and development now use independent Tempest tokens
for the same station. Both active credential files are outside
Git and protected with mode 600. The original configuration
backup is also protected with mode 600 and contains the retired
token. See [rollback limitations](DEPLOYMENT.md#38-rollback-limitations)
before restoring any credential-bearing backup.

The original shared token still returned live data after it was
removed from the Tempest interface. Independent API testing
confirmed HTTP 401 at 12:14:54 MST. The cause of the delayed
rejection remains unknown. Both replacement tokens returned
HTTP 200 with fresh weather observations.

Final validation at **12:43:24 MST was 30/30 PASS**. Scheduled
development weather retrievals after the cutoff returned fresh
API data. All six S3 publications were fresh and passed after
the cutoff. Visual checks passed for all four production and
development camera images and weather overlays. Repository and
scheduler integrity and Pi health checks passed. The credential
scan found zero replacement-token matches across 35,217 lines
(33,763 application log lines and 1,454 accessible journal
lines). Scan coverage was limited to those records.

Legacy application source and both schedules were unchanged.
Historical Git exposure, current camera credentials, the shared
Linux account, and the outstanding encrypted microSD backup
remain relevant to deployment readiness. See the
[Phase 10 readiness plan](ROADMAP.md#22-phase-10-deployment-readiness).

## 13. Git history remediation

Rewriting repository history is a
separate controlled maintenance activity.

It can affect:

- Commit identifiers.
- Existing branches.
- Release tags.
- Local clones.
- Production rollback references.
- Contributor working environments.

Before rewriting history:

- Establish a protected recovery baseline.
- Identify affected branches and tags.
- Coordinate with authorized contributors.
- Rotate affected credentials.
- Establish replacement release references.
- Verify the resulting repository.

Historical copies may remain in clones,
backups, forks, caches, or other systems.

Do not assume that history rewriting
eliminates every historical copy.

No repository history rewrite was
performed during Phase 6 documentation.

## 14. Repository access management

Review GitHub repository visibility,
ownership, and collaborator permissions.

The repository should remain under
appropriate organizational control.

Recommended practices include:

- Individual administrator accounts.
- Multifactor authentication.
- Least-privilege collaborator access.
- Protected recovery arrangements.
- Review of inactive collaborators.
- Review of SSH keys and access tokens.
- Controlled production release changes.

Avoid sharing personal GitHub account
credentials between volunteers.

The repository is owned by `wagparks`, the dedicated Dog Park
GitHub user account. GitHub browser sign-in uses two-factor
authentication (2FA). The primary email is `it@whitefishdogpark.org`.
The backup email and recovery arrangements were verified.
The primary administrator's personal 1Password vault holds
the login and time-based one-time password (TOTP). This leaves
both factors and administrative recovery dependent on one
administrator. See [Handover](HANDOVER.md) for the planned
Board-controlled recovery arrangement.

The sole registered `wagparks` SSH authentication key, `park RPi4`,
is RSA 3072-bit. Its public fingerprint matched the production Pi
key exactly. The Pi authenticates as `wagparks`, and MacBook
Git access uses an individual collaborator identity. Both SSH
identities and repository read access were verified after enabling
2FA. Push permissions were outside that validation.

The production key has account-level read/write access. Retain it
for current operation and plan a repository-specific, read-only
deploy key for Phase 10. Repository visibility remains a separate
review item.

## 15. Local filesystem permissions

Git exclusions do not protect files
from other local operating system users.

Recommended permissions on Linux and
macOS include:

| File or directory | Recommended mode |
| --- | --- |
| Private application configuration | 0600 |
| Private camera configuration | 0600 |
| Private weather configuration | 0600 |
| Private runtime directory | 0700 |
| Private log directory | 0700 |
| AWS configuration directory | 0700 |
| AWS credential files | 0600 |
| SSH private keys | 0600 |
| Protected backup directory | 0700 |

Permissions must also be accompanied
by appropriate ownership.

Review parent directory permissions
and operating system access controls.

These recommendations do not protect
against an authorized privileged user
or compromise of the application account.

## 16. Local development permission findings

The December 8, 2026 MacBook inventory
observed:

| Path | Observed mode |
| --- | --- |
| config.json | 0644 |
| .webcamData.json | 0644 |
| runtime directory | 0755 |
| .venv directory | 0755 |

The MacBook development configuration
was established for offline testing
using placeholder camera credentials.

Nevertheless, private configuration
files should use restrictive permissions
before real credentials are introduced.

The runtime directory should also
receive appropriate protection.

The virtual environment does not
normally contain operational secrets.

Its observed permissions do not
independently establish a security defect.

## 17. Local permission inspection

The following example reports permissions
without displaying file contents:

```bash
cd ~/Developer/park-cam-dev
source .venv/bin/activate

python - <<'PY'
from pathlib import Path
import stat

for name in (
    "config.json",
    ".webcamData.json",
    ".weatherStationData.json",
    "runtime",
    "logs"
):
    path = Path(name)

    if path.exists():
        mode = stat.S_IMODE(path.stat().st_mode)
        print(f"{name}: {mode:04o}")
    else:
        print(f"{name}: not present")
PY
```

Review the output in the context of
the intended application environment.

Do not print private configuration
contents to inspect permissions.

## 18. Local permission remediation

After confirming the intended directory
and file ownership, an authorized
administrator may restrict permissions.

Example for the local development
checkout:

```bash
cd ~/Developer/park-cam-dev

for path in \
    config.json \
    .webcamData.json \
    .weatherStationData.json
do
    if [ -f "$path" ] && [ ! -L "$path" ]; then
        chmod 600 "$path"
    fi
done

for path in runtime logs
do
    if [ -d "$path" ] && [ ! -L "$path" ]; then
        chmod 700 "$path"
    fi
done
```

These commands modify local filesystem
permissions.

They do not change file contents.

They do not recursively restrict
existing directory contents.

Inspect existing sensitive files
separately where necessary.

Do not use recursive permission changes
without understanding the affected files.

## 19. AWS environment separation

Development and production use separate
S3 publishing destinations.

| Environment | Bucket |
| --- | --- |
| Development | whitefish-dog-park-cam-dev |
| Production | whitefish-dog-park-cam |

The development environment uses the
dedicated dogpark-dev AWS profile.

The application validates the intended
environment, directory name, and AWS
publishing destination.

Production requires an authorized
production AWS profile.

The actual production profile and
permissions require verification.

Application validation is an additional
safeguard, not an IAM security boundary.

## 20. Development IAM protections

The dedicated development AWS identity
has permissions for the development
bucket.

The configured development policy
explicitly denies access to the
production bucket and its objects.

Phase 6 validation confirmed:

- Authorized development identity.
- Development bucket access.
- Successful development object writes.
- Successful development object reads.
- Denied production bucket listing.

A deliberate production write was
not attempted using the development
identity.

The explicit production denial should
remain in place.

Do not expand development permissions
to resolve unrelated operational issues.

## 21. Production IAM requirements

The production application should use
a dedicated authorized AWS identity.

Grant only the permissions required
for its operational responsibilities.

Review the need for:

- Publishing approved image objects.
- Reading required object metadata.
- Accessing required bucket information.

The application should not ordinarily
require:

- IAM administration.
- AWS account administration.
- Bucket deletion.
- Bucket policy modification.
- Unrestricted access to unrelated buckets.
- Unrestricted object deletion.

The current production IAM permissions
have not been fully audited.

Review them before approving the
redesigned production deployment.

## 22. AWS credential management

The application uses named AWS profiles
through boto3.

Do not embed AWS access keys in Python
source or tracked configuration templates.

Protect local AWS credential files.

Review:

- Active access keys.
- Identity ownership.
- Last-used information.
- Required permissions.
- Credential rotation arrangements.
- Revocation procedures.

Use temporary credentials where practical.

If long-lived credentials are required
for unattended operation, restrict their
permissions and maintain a documented
rotation procedure.

Do not disable existing credentials
before verifying the intended replacement,
unless immediate revocation is necessary
to contain a security incident.

## 23. AWS administrative access

AWS account administration should
remain under organizational control.

Recommended practices include:

- Multifactor authentication.
- Protected account recovery information.
- Restricted administrative identities.
- Separate application publishing identities.
- Review of billing and account activity.
- Review of unused access keys.

Do not use AWS root account credentials
for routine application publishing.

Confirm authorized successor access
without sharing individual administrator
credentials.

## 24. Public S3 image access

Public read access to selected webcam
images is an intentional system feature.

The production website depends on
public image availability.

Public read access does not require
public write access.

The development bucket was configured
to allow public reading of three
specific webcam image objects.

The production bucket has a broader
public object-read policy.

Review production public access scope
as a separate controlled security
improvement.

Do not change bucket policies without
validating website compatibility.

## 25. S3 storage protection

The development and production buckets
were observed using server-side encryption
with S3-managed keys.

Encryption at rest does not prevent
authorized or publicly permitted object
reads.

Production bucket versioning was
observed to be disabled.

Previous overwritten images should
not be assumed recoverable.

Review versioning, lifecycle policies,
access logging, and monitoring requirements
against organizational needs and costs.

Do not enable indefinite image retention
without considering visitor privacy.

## 26. Shared operating system account

Development and production currently
share the park Raspberry Pi and
operating system account.

Separate working directories and
AWS profiles reduce accidental
environment crossover.

They do not prevent a compromised
process running under the shared
account from accessing other files
available to that account.

Stronger isolation may eventually
include:

- Separate operating system accounts.
- Separate service credentials.
- Restricted filesystem access.
- Dedicated development hardware.

Evaluate these improvements without
unnecessarily disrupting production.

## 27. Camera authentication

Camera authentication information is
stored in the private camera configuration.

Use authorized camera accounts with
only the permissions required for
their intended responsibilities.

Where supported, distinguish snapshot
retrieval accounts from administrative
accounts.

Review default accounts and unused
credentials.

Coordinate camera credential rotation across production and
development. The pavilion mounts are too high for volunteers
to assume safe recovery access. Password changes use the camera's
local browser interface, and app-based password changes are
unavailable. Confirm model-specific management and recovery
capabilities before any change. Prefer a separate restricted
snapshot account where supported, retain protected administrator
access, and still rotate any exposed administrator credential.

Attempt rotation only on site with verified administrator access
and a recovery procedure the team can safely carry out. Work on
one camera at a time, starting with North. Verify fresh browser
authentication and scheduled captures and publications in both
environments before considering East. Stop on any authentication
or recovery uncertainty. A factory reset requires safe physical
access. If recovery confidence is insufficient, defer rotation
to the proposed spring flagpole relocation and follow the
[exposure and approval criteria](ROADMAP.md#22-phase-10-deployment-readiness).

Do not include camera passwords in
command arguments or shared diagnostic
output.

## 28. Camera transport security

The current camera capture implementation
uses HTTP Digest authentication over HTTP.

Digest authentication does not provide
transport encryption for the complete
HTTP session.

The returned camera image is not
protected by TLS in this configuration.

Restrict camera access to authorized
network paths.

Do not expose camera administration
or snapshot endpoints directly to
the public internet.

Evaluate HTTPS support and stronger
network isolation as future improvements.

Verify camera firmware compatibility
before changing transport settings.

## 29. Weather API security

The weather API configuration uses:

    .weatherStationData.json

The configured endpoint is stored
under dataRequestEndPoint.

The endpoint may contain authentication
information.

Treat the complete credential-bearing
URL as sensitive.

Do not include it in:

- Logs.
- Documentation.
- Shared screenshots.
- Shell command arguments.
- Public issue reports.

Review weather API credential rotation
because the configuration file was
previously tracked in Git.

## 30. Raspberry Pi access security

Restrict Raspberry Pi administration
to authorized maintainers.

Recommended practices include:

- Individual accountable access where practical.
- SSH public-key authentication.
- Protected SSH private keys.
- Review of authorized keys.
- Restricted administrative privileges.
- Supported operating system updates.
- Review of unnecessary services.

Do not disable an existing access
method until a replacement has been
verified.

Avoid exposing SSH directly to the
public internet.

Use the authorized Tailscale access
arrangement for remote administration.

## 31. Tailscale access management

The Dog Park tailnet contains only the production Pi. Its
machine share to the authorized administrator is restricted to
TCP 22 and 80. The saved policy tests passed, and live checks
confirmed SSH authentication and an HTTP 200 response after
obsolete registrations were removed. The key review showed no
outstanding Tailscale authentication keys or API access tokens.

The Pi's device key expiry is disabled for unattended operation.
Review device authorization regularly and revoke access when a
device or administrator is retired. GitHub 2FA also protects fresh
GitHub-authenticated access to the Tailscale admin console.

Confirm:

- Appropriate administrative ownership.
- Authorized user accounts.
- Authorized devices.
- Device enrollment arrangements.
- Access policy requirements.
- Device expiration behavior.
- Recovery procedures.

Remove obsolete access when it is
safe to do so.

Avoid changing access policies or
device enrollment without a verified
alternative administration path.

The existing Tailscale arrangement
has not received a comprehensive
security policy audit.

## 32. Physical and network security

Protect park infrastructure against
unauthorized physical access.

Review:

- Raspberry Pi enclosure.
- Network switch access.
- Camera cabling.
- Outdoor connectors.
- Equipment power supplies.
- Router administration.
- Park Wi-Fi configuration.

Public or visitor Wi-Fi access should
not automatically grant access to
administrative equipment.

The actual network segmentation and
visitor access restrictions require
verification.

Do not assume that a local network
is inherently trusted.

## 33. Application configuration safeguards

The redesigned application validates
important configuration properties.

These include:

- Intended environment.
- AWS profile and bucket.
- Required production publishing.
- Camera configuration structure.
- Camera object naming.
- Image processing settings.
- Required application locking.
- Runtime path conflicts.

These checks reduce accidental
misconfiguration.

They do not establish complete
filesystem or process isolation.

Do not treat application configuration
validation as a substitute for
operating system or IAM controls.

## 34. Runtime data protection

The redesigned application uses
restricted permissions when creating
important runtime files.

Persistent state and weather cache
updates use temporary files and
replacement procedures.

The application lock prevents
overlapping execution within the
same configured locking environment.

Existing files and directories may
retain previously assigned permissions.

Review actual permissions rather than
assuming that application creation
defaults apply to every existing file.

## 35. Logging security

Application logs should provide
diagnostic information without exposing
authentication secrets.

The redesigned application uses
sanitized error reporting in important
camera, weather, and AWS operations.

Review new logging statements for
potential credential exposure.

Avoid logging:

- Complete operational configuration.
- Authentication headers.
- Credential-bearing URLs.
- AWS secret access keys.
- Camera passwords.
- Telegram bot tokens.

Debug logging can increase the amount
of operational information recorded.

Review production logging levels
before deployment.

## 36. Diagnostic information sharing

Before sharing terminal output,
screenshots, or diagnostic files:

1. Identify the intended recipient.
2. Review the contents for secrets.
3. Remove unnecessary private information.
4. Preserve relevant technical evidence.
5. Use an authorized sharing channel.

Avoid collecting full process command
arguments when they may contain secrets.

Do not display historical private
Git file contents during routine
repository inventory.

Redaction must remove the sensitive
information itself rather than merely
obscuring its appearance.

## 37. Dependency security

The Phase 6 application retains
the following direct dependencies:

- boto3 1.26.27
- Pillow 9.4.0
- requests 2.28.1

These versions were retained for
compatibility with the existing
application environment.

They require a separate vulnerability
and compatibility review.

A successful pip check does not
establish dependency security.

Review both direct and transitive
dependencies.

Test approved upgrades in development
before production deployment.

Do not assume that pinned versions
remain secure indefinitely.

## 38. Operating system security

Maintain a supported Raspberry Pi
operating system.

Review security updates periodically.

Coordinate updates with operational
requirements and recovery arrangements.

Avoid combining unrelated operating
system upgrades and application
releases.

Review unnecessary services and
administrative access.

Verify application operation after
approved maintenance.

The existing Bookworm installation
requires an ongoing maintenance plan.

## 39. Telegram notification security

Telegram notifications are implemented in the redesigned
application.

Protect bot tokens, private destination identifiers,
and notification configuration.

The notification implementation
should:

- Exclude tokens from Git.
- Exclude tokens from logs.
- Restrict intended notification recipients.
- Use encrypted API transport.
- Apply bounded request timeouts.
- Avoid exposing private camera credentials.
- Avoid unnecessary visitor information.

A compromised bot token should be
revoked and replaced.

Use separate private development and production destinations.
Verify the configured destination before enabling notifications.

Environment-specific message prefixes are derived from the
validated application environment. Prefixes do not establish
destination authorization or prevent an incorrect chat ID.

Never include bot tokens or private destination identifiers
in tracked files or shared diagnostic output.

Organizational credential recovery and a second authorized
administrator remain outstanding handover requirements.

## 40. Independent monitoring security

A future external monitoring application
is proposed for a separate Mac mini.

It should use only the access required
for its monitoring responsibilities.

Prefer read-only connectivity and
image freshness checks.

Do not grant production publishing
permissions merely to monitor availability.

Protect notification credentials
and monitoring configuration.

Evaluate organizational ownership
and recovery arrangements before
depending on personally owned
monitoring equipment.

## 41. Backup security

Operational backups may contain
authentication credentials.

Protect backups through:

- Restricted access.
- Appropriate encryption.
- Controlled storage locations.
- Documented recovery arrangements.
- Review of retained historical secrets.
- Secure disposal when no longer required.

Maintain recoverable copies outside
the Raspberry Pi where practical.

A backup is not fully validated
until restoration has been tested.

Do not commit operational backups
to the source repository.

## 42. Visitor privacy

The webcam system publishes images
of a publicly accessible dog park.

Review image collection and publication
practices against organizational
privacy requirements.

Avoid unnecessary collection or
retention of visitor information.

Restrict access to nonpublic camera
administration interfaces and any
additional recordings.

The current application does not
automatically blur park visitors.

Person detection and privacy blurring
are planned future improvements.

Automated blurring must not be
represented as guaranteed anonymity.

## 43. Security incident response

If credential exposure or unauthorized
access is suspected:

1. Record the time and observed evidence.
2. Identify affected systems and credentials.
3. Preserve relevant diagnostic information.
4. Notify authorized organizational contacts.
5. Contain unauthorized access.
6. Rotate or revoke affected credentials.
7. Verify authorized system operation.
8. Review related accounts and permissions.
9. Document the incident and follow-up.

Immediate containment may take
precedence over normal maintenance
procedures during an active compromise.

Do not destroy relevant evidence
while attempting recovery.

## 44. Administrator access changes

When administrative responsibility
changes:

- Establish successor access.
- Verify account recovery arrangements.
- Transfer necessary operational knowledge.
- Review administrative permissions.
- Remove obsolete individual access.
- Rotate shared secrets where appropriate.
- Verify continued application operation.
- Update the protected access inventory.

Do not transfer personal account
passwords as a substitute for
organizational access management.

See HANDOVER.md for the broader
administrator succession procedure.

## 45. Outstanding security work

| Priority | Improvement |
| --- | --- |
| High | Assess historical credential exposure |
| High | Rotate affected valid credentials |
| High | Verify repository visibility and access |
| High | Reverify restricted production IAM permissions before cutover |
| High | Establish protected recovery backups |
| Medium | Restrict local development permissions |
| Medium | Review dependency vulnerabilities |
| Medium | Review production public S3 access |
| High | Reduce single-administrator recovery dependency and establish Board-controlled credential recovery |
| Medium | Replace the Pi's account-level GitHub key with a read-only repository deploy key in Phase 10 |
| Medium | Revisit formal GitHub Organization ownership after production deployment stabilizes |
| Medium | Review local network segmentation |
| Medium | Review Tailscale access policies |
| Future | Improve operating system isolation |
| Future | Evaluate encrypted camera transport |
| Future | Implement secure notification handling |
| Future | Implement visitor privacy improvements |

These priorities are proposed and
should be reviewed by the responsible
administrator.

Evidence of active compromise requires
immediate reassessment of priorities.

## 46. Security review cadence

Recommended review intervals:

| Frequency | Activity |
| --- | --- |
| Monthly | Review operational security issues |
| Quarterly | Review accounts, access and dependencies |
| Annually | Review ownership and recovery arrangements |
| After releases | Review configuration and permissions |
| After personnel changes | Review and revoke obsolete access |
| After suspected exposure | Assess and contain immediately |

These are recommended practices,
not existing automated review schedules.

Record significant findings and
remediation decisions.

## 47. Security principles

- Keep authentication secrets out of Git.
- Treat historically committed credentials
  as potentially exposed.
- Rotate and revoke exposed credentials.
- Apply least-privilege access.
- Maintain separate AWS publishing identities.
- Protect local operational files.
- Preserve organizational account ownership.
- Avoid unnecessary public access.
- Protect visitor privacy.
- Review dependencies and operating systems.
- Maintain tested recovery arrangements.
- Document security decisions and limitations.

Security is an ongoing operational
responsibility rather than a one-time
development milestone.

Update this guide as the application,
infrastructure, and organizational
requirements evolve.
