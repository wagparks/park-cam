# Development Roadmap

Whitefish Dog Park Webcam System

Roadmap baseline: December 14, 2026

## 1. Purpose

This document records the development history, current project
status, remaining deployment milestones, future enhancements,
and acceptance requirements for the webcam system.

It is intended for developers, system administrators, and
Dog Park organizational leadership.

The roadmap is a planning document. Proposed features,
implementation approaches, and observation periods are not
automatically approved operational requirements.

## 2. Project Objectives

The webcam system should provide:

- Reliable unattended image collection and publication.
- Predictable camera rotation and failure recovery.
- Accurate and clearly identified weather information.
- Safe separation of development and production environments.
- Controlled resource consumption on Raspberry Pi hardware.
- Actionable operational notifications.
- Secure configuration and credential management.
- Maintainable software and operational documentation.
- Reproducible deployment and rollback procedures.
- Organizational continuity beyond the current administrator.

Reliability, security, maintainability, and operational
continuity take precedence over optional visual enhancements.

## 3. Current Development Baseline

At the December 14 security checkpoint, development HEAD was
`be500574fe96cdfb6d9895eafcec94fc08a83782`.

The Phase 6I executable baseline was commit 9b4dc72,
completing end-to-end integration testing.

Subsequent Phase 6J work validated the development application
on the park Raspberry Pi.

Phase 6K adds comprehensive operational documentation and
Python source documentation without changing the normalized
executable abstract syntax trees of the application modules.

At the completion of Phase 6K.8:

| Validation measure | Result |
| --- | --- |
| Application modules | 10 |
| Documented definitions | 99 of 99 |
| Source documentation coverage | 100 percent |
| New docstrings | 74 |
| Net docstring lines added | 2244 |
| Executable AST differences from baseline | None |
| Automated regression tests | 626 passed |
| End-to-end integration tests | 38 passed |
| Test failures, errors, and skips | None |

The 38 integration tests are included in the complete
626-test regression suite and were also executed separately.

The documentation milestone commit and tag are established
during Phase 6K.10, not by this document.

## 4. Production Baseline

The existing production implementation remains associated
with the northCamera branch and the production-2026-12-03 tag.

The December 14 legacy production HEAD is
`c4366159aa513e24ae787d4c49bdff9e66cd6215`. The earlier
December 3 tag remains a historical recovery reference. See
[Deployment](DEPLOYMENT.md#3-current-release-baseline) for the
baseline and credential-aware rollback requirements.

Development validation does not constitute production
deployment or authorization to modify production equipment.

The legacy production application remains separate from
the redesigned development application until an approved
cutover is completed.

## 5. Milestone Overview

| Phase | Description | Status at roadmap baseline |
| --- | --- | --- |
| 1-5 | Application foundation and reliability | Complete |
| 6A-6I | Camera rotation, state, resource management, integration | Complete |
| 6J | Raspberry Pi live development validation | Complete |
| 6K | Documentation and development checkpoint | In progress |
| 7 | Telegram notifications | Development validated |
| 8 | Scheduled development operation | Operational; production readiness in progress |
| 9 | Development Squarespace page | Deferred |
| 10 | Production deployment | Planned |
| 11 | Image quality and patron privacy | Future |
| 12 | Daylight-aware camera operation | Future |
| 13 | Independent infrastructure monitoring | Future |

Completion of a development milestone does not imply
completion of its production deployment.

Security remediation and investigation of operational
incidents may proceed independently of this sequence.

## 6. Milestone Dependencies

The intended development sequence is:

```mermaid
flowchart TD
    A[Phase 6 development and documentation] --> B[Phase 7 Telegram]
    B --> C[Phase 8 scheduled development]
    C --> D[Phase 10 deployment readiness]
    D --> E[Production cutover]
    E --> F[Post-deployment observation]
    F --> G[Phase 11 image improvements]
    F --> H[Phase 12 daylight operation]
    F --> I[Phase 13 independent monitoring]
    C -. Optional .-> J[Phase 9 development website]
    K[Security assessment and remediation] --> D
    L[Camera reliability investigation] --> D
```

Phase 9 is optional and is not a prerequisite for Phase 10.

Phases 11 through 13 may be reprioritized after production
deployment based on operational needs.

Urgent security remediation and incident response must not
be delayed solely to preserve roadmap ordering.

## 7. Completed Application Foundation

Phases 1 through 5 established the application foundation
and initial reliability improvements.

The redesigned application provides:

- Explicit application configuration.
- Development and production environment validation.
- Private configuration exclusions from Git.
- Controlled application logging.
- Application-level execution locking.
- Validated camera snapshot retrieval.
- Weather retrieval with fallback behavior.
- Configurable image processing.
- Validated AWS publication.
- Automated regression testing.

These capabilities form the foundation for subsequent
camera rotation, persistent state, and operational monitoring.

## 8. Phase 6A-6I: Camera Rotation and Reliability

Completed development capabilities include:

- Configuration-driven camera selection.
- Rotation based on the last attempted camera.
- Support for enabled and disabled cameras.
- Persistent per-camera execution statistics.
- Persistent success and failure information.
- Recovery of interrupted camera attempts.
- Corrupted state quarantine and reconstruction.
- Atomic state and weather cache replacement.
- Abandoned temporary file cleanup.
- Generic camera-specific AWS publication.
- Partial publication failure reporting.
- Explicit image and network resource cleanup.
- Removal of unnecessary local web publication functionality.
- End-to-end integration testing.

The complete regression suite contains 626 tests at the
validated Phase 6I baseline.

## 9. Phase 6J: Raspberry Pi Development Validation

Phase 6J validated the redesigned application using the
park Raspberry Pi and isolated development AWS resources.

Validation included:

- Raspberry Pi Python environment and dependencies.
- Complete automated regression testing.
- Development configuration validation.
- Development AWS identity and permissions checks.
- Live camera snapshot retrieval.
- Live weather retrieval.
- Image processing and publication.
- Verification of published development JPEG objects.
- Camera rotation and persistent state transitions.
- Failure isolation and subsequent recovery.
- Resource consumption and system health inspection.
- Preservation of the existing production installation.

Eight controlled live development cycles were performed.

The north camera completed four successful cycles.
The east camera completed two successful cycles and
experienced two failed cycles.

The failed east camera cycles did not prevent subsequent
north camera operation.

Both cameras completed successful cycles by the final
Phase 6J validation checkpoint.

The root cause of the intermittent east camera HTTP
timeouts remains unresolved.

Controlled live validation does not establish long-term
unattended reliability. Phase 8 addresses that requirement.

## 10. Phase 6K: Documentation and Checkpoint

Phase 6K establishes comprehensive technical and operational
documentation.

| Subphase | Deliverable |
| --- | --- |
| 6K.1 | Development baseline validation |
| 6K.2 | Repository inventory |
| 6K.3 | Overview and architecture |
| 6K.4 | Configuration and infrastructure |
| 6K.5 | Operations and troubleshooting |
| 6K.6 | Deployment and rollback |
| 6K.7 | Security and administrator handover |
| 6K.8 | Python source documentation and regression |
| 6K.9 | Roadmap and definition of done |
| 6K.10 | Final validation, commit, push, and milestone tag |

Phase 6K.8 has achieved complete source documentation
coverage across all ten application modules.

Phase 6K is complete only after the final documentation
review, validation, Git commit, push, and milestone tag
have been verified.

## 11. Phase 7: Telegram Notification Objectives

Introduce operational notifications for camera failures
and subsequent recovery.

Notifications should identify actionable conditions without
creating excessive messages during temporary failures.

Notification delivery must not become a prerequisite for
successful image processing or AWS publication.

Telegram is disabled by default. Development can opt in
for controlled validation. Production activation remains a
separate deployment decision.

### Phase 7A: Infrastructure and account readiness

Phase 7A infrastructure and account migration checks passed.
The Dog Park Telegram account and bot were established, the
Dog Park and personal tailnets were separated, and restricted
Pi access was verified. The organizational IT mailbox is the
GitHub primary email and verified Tailscale administrative
contact. GitHub 2FA, recovery, and post-change read access
checks were confirmed. The production branch and commit were
preserved during the migration.

Phase 7A.11.13 records these decisions in the infrastructure,
security, handover, operations, and roadmap documents. This
documentation update is ready for acceptance after review and
validation. The next software milestone is Phase 7.4, Telegram
notification implementation and validation.

Deferred work includes a Board-designated backup administrator,
Board-controlled credential storage and recovery, a read-only
repository deploy key for the production Pi in Phase 10, and
revisiting GitHub Organization ownership after the redesigned
application is deployed and stable.

### Phase 7.4: Development validation checkpoint

On December 9, 2026, the development sender and its persistent
per-camera alert state were validated from the MacBook, starting
from commit `489c005`. An isolated simulated camera cycle sent one
failure alert on the second consecutive failure. A third failure
sent no duplicate. A separate isolated run recreated the confirmed
failure state and sent one recovery alert on the next successful
cycle. Another success sent no duplicate.

Telegram confirmed both deliveries, and the administrator verified
both phone notifications in the development chat. The simulations
used temporary camera state and made no camera or AWS requests.
The automated regression suite passed all 649 tests, including
credential-free simulations of delivery errors.

The initial isolated validation was followed by scheduled
development operation with Telegram alerts enabled.

On December 12, 2026, an authorized physical East camera fault
test confirmed failure notification delivery and subsequent
recovery notification delivery. The North camera continued
successful publication during the test.

Application-side duplicate suppression was verified. The
physical North camera fault test was deferred.

The 649-test regression baseline passed on both the MacBook
and Raspberry Pi before Phase 8F changes.

Phase 8F adds production configuration support and
environment-specific notification prefixes. Three additional
automated tests bring the regression total to 652.
All 652 tests passed on the MacBook on December 12, 2026,
in 4.317 seconds, with no failures or errors.

All 652 tests also passed on the park Raspberry Pi on
December 12, 2026, in 35.525 seconds, with no failures or
errors. Total regression wall time was 36.563 seconds.

The validated Phase 8F application commit is 387b000.

Phase 8F validation results:

| Validation | Result |
| --- | --- |
| MacBook regression | 652 passed in 4.317 seconds |
| Raspberry Pi regression | 652 passed in 35.525 seconds |
| End-to-end integration tests | 42 passed |
| Scheduled East camera execution | Passed under 387b000 |
| Scheduled North camera execution | Passed under 387b000 |
| Development Telegram destination | Delivery confirmed |
| Production Telegram destination | Delivery confirmed |
| iPhone message receipt | Both messages received |
| Legacy production commit | Unchanged at 14a3bf1 |
| Production and development cron schedules | Unchanged |
| Raspberry Pi throttling after regression | 0x0 |

At the December 12, 2026, 12:03 MST operational checkpoint,
the development application had completed 429 camera cycles,
with 423 successes and six failures. Three failures were
intentional physical East camera fault-test events. Excluding
those three events, the adjusted success rate was 99.30 percent.

Both cameras had zero consecutive failures at this checkpoint.

The physical East camera fault test passed. The physical
North camera fault test remains deferred and is not recorded
as a completed physical validation.

Phase 8F application and live routing validation is complete.
The isolated Telegram routing tests did not activate
notifications in the legacy production application.

Production activation remains a separate deployment decision.
Remaining deployment preparation includes rollback rehearsal,
production configuration verification, and the final deployment
readiness review.

## 12. Phase 7: Proposed Notification Behavior

The initial proposed behavior is:

- Track consecutive failures independently for each camera.
- Make the failure threshold configurable.
- Initially evaluate a threshold of two consecutive failures.
- Notify when a camera reaches its configured threshold.
- Suppress duplicate notifications during a continuing incident.
- Notify on recovery after a failure notification was sent.
- Persist notification state across application invocations.
- Avoid notifying for intentionally disabled cameras.
- Treat notification delivery failures as nonfatal.
- Use bounded network timeouts and controlled retry behavior.
- Distinguish development notifications from production alerts.

The exact threshold, reminder cadence, notification state
schema, and retry policy require design approval.

The design must explicitly address unsuccessful notification
delivery, ambiguous delivery outcomes, and process interruption
between notification delivery and local state persistence.

Exactly-once notification delivery must not be assumed.

## 13. Phase 7: Notification Security

Telegram bot tokens and destination identifiers must be
managed through appropriate private configuration.

Do not commit authentication tokens to Git.

Do not include tokens in logs, exception messages, example
configuration, or shared diagnostic output.

Development notification tests must not inadvertently send
production incident alerts.

Evaluate separate development destinations or clearly
identified development messages.

The bot account, destination ownership, recovery procedures,
and administrative responsibilities must be documented.

Notification delivery should not disclose camera credentials,
weather API credentials, private network information, or
unnecessary personal information.

## 14. Phase 7: Acceptance Requirements

Phase 7 should demonstrate:

- Validated notification configuration.
- Disabled notification operation without network activity.
- Correct per-camera failure threshold behavior.
- Duplicate alert suppression.
- Recovery notification behavior.
- Persistent notification state.
- Correct handling of interrupted executions.
- Nonfatal notification service failures.
- Development and production separation.
- Credential-safe diagnostics.
- Automated unit and integration test coverage.
- Successful complete regression testing.
- Controlled live development notification validation.
- Updated source and operational documentation.

The regression test count is expected to increase beyond
the Phase 6 baseline as notification tests are added.

## 15. Phase 8: Scheduled Development Objectives

Operate the redesigned development application unattended
on the park Raspberry Pi before production deployment.

The existing production scheduler must remain operational
until an approved production cutover.

Development scheduling must use the development checkout,
Python environment, runtime paths, AWS profile, and bucket.

Separate application locks prevent overlapping executions
within each environment but do not prevent development and
production from accessing the same physical cameras.

## 16. Phase 8: Scheduling Design

Evaluate an independent development schedule that minimizes
competition with production camera snapshot requests.

The existing production schedule runs every five minutes.

A development schedule offset from production execution
may reduce simultaneous requests, but a time offset alone
does not guarantee that execution windows cannot overlap.

Review:

- Normal and failure-case execution durations.
- Camera connection and read timeouts.
- Retry delays.
- Weather retrieval duration.
- AWS publication duration.
- Notification delivery duration.
- Lock contention and skipped executions.
- Raspberry Pi resource consumption.

If reliable separation cannot be established, consider
reduced development frequency or a coordinated scheduling
mechanism.

The exact development schedule is not yet approved.

## 17. Phase 8: Observation Period

A continuous observation period of approximately 48 to
72 hours is proposed before production deployment.

The observation period should include daytime and nighttime
operation and normal scheduled execution.

The duration is a planning proposal, not a guarantee of
reliability or an automatic deployment authorization.

Extend or restart the observation period when significant
application changes or unresolved incidents invalidate
the collected evidence.

Record the observed behavior and obtain explicit agreement
on deployment readiness.

## 18. Phase 8: Operational Measurements

Collect evidence for:

- Scheduled execution frequency.
- Successful and failed camera attempts.
- Consecutive camera failures.
- Camera rotation behavior.
- Snapshot retrieval duration.
- Weather availability and observation age.
- AWS publication success and partial failures.
- Development image freshness.
- Notification delivery and recovery behavior.
- Application execution duration.
- Lock contention.
- Raspberry Pi memory and swap usage.
- CPU temperature and throttling indicators.
- Storage availability.
- Network errors and connectivity.
- Unexpected process termination or system reboot.

Do not invent numerical acceptance thresholds before
reviewing the expected operating conditions and baseline
measurements.

Known camera hardware or firmware issues must be distinguished
from application regressions where evidence permits.

## 19. Phase 8: Acceptance Requirements

Scheduled development acceptance should establish:

- Correct unattended execution.
- Continued production operation.
- Appropriate development AWS isolation.
- Predictable camera rotation.
- Correct persistent state transitions.
- Effective failure and recovery notifications.
- No unexplained resource growth.
- No accumulation of abandoned temporary files.
- Acceptable image freshness.
- No unresolved application regression.
- Documented review of known camera reliability issues.
- Recorded observation results.

A successful observation period supports, but does not
replace, the Phase 10 deployment readiness review.

## 20. Phase 9: Development Squarespace Page

A separate development webcam page remains deferred.

Direct inspection of development S3 images currently
provides sufficient visual validation.

If a development page becomes useful, evaluate:

- A separate page excluded from normal navigation.
- Appropriate access restrictions.
- Search engine indexing controls.
- Development image references.
- Clear development identification.
- Preservation of production website configuration.

Restricting access to a Squarespace page does not make
its underlying publicly readable S3 objects private.

Phase 9 is not required before production deployment.

## 21. Phase 10: Production Deployment Objectives

Deploy the validated redesigned application without
unnecessary interruption of the existing webcam service.

Preserve:

- Production website image references.
- Existing camera-specific and shared image object names.
- Default output dimensions of 1024 by 768 pixels.
- Existing branding and weather presentation.
- Required production configuration.
- Appropriate production scheduling.
- A verified recovery path to the previous installation.

Follow [Deployment](DEPLOYMENT.md) for detailed planning.

## 22. Phase 10: Deployment Readiness

Before authorizing production cutover:

- Complete Phase 7 notification acceptance.
- Complete Phase 8 scheduled development acceptance.
- Identify the exact approved release candidate.
- Verify complete automated regression results.
- Review known camera reliability issues.
- Assess historical credential exposure.
- Complete required credential remediation.
- Verify production AWS identity and permissions.
- Confirm private configuration migration requirements.
- Confirm production Python environment requirements.
- Verify sufficient storage and system resources.
- Prepare protected backups.
- Review and rehearse rollback procedures where practical.
- Establish cutover and rollback decision criteria.
- Obtain appropriate deployment authorization.

Security issues must be evaluated according to their risk.
Potentially exposed credentials must not remain active
solely because deployment has not yet occurred.

### December 14–18 readiness plan

| Day | Activity |
| --- | --- |
| Monday, Dec 14 | AWS and Tempest remediation complete. [Final validation](SECURITY.md#december-14-2026-remediation-checkpoint) was 30/30 PASS. |
| Tuesday, Dec 15 | Read-only camera research. Identify exact Amcrest models and firmware, confirm Digest authentication, consult model-specific manuals, and assess local account and snapshot permissions, password rules, lockout, configuration export and recovery. Review camera reachability, port forwarding, UPnP, Amcrest remote access and GitHub visibility and access. Prepare a rotation and validation procedure without changing camera settings or credentials. |
| Wednesday, Dec 16 | Review operational stability and exposure findings, and prepare for microSD backup and recovery. |
| Thursday, Dec 17 | On site, create and verify a protected, encrypted microSD backup and install and test remote power recovery. Attempt camera rotation only if local access and safe recovery are established. Otherwise defer to the proposed spring flagpole relocation. |
| Friday, Dec 18 | Provisional production go/no-go. Review exposure findings, camera health, backup and rollback readiness and the other Phase 10 prerequisites. |

If camera rotation is deferred, document the exposure assessment,
remaining risk, any interim controls and the spring follow-up.
Proceed with Friday cutover only if the assessment supports
deferral and the responsible deployment approver explicitly
accepts the residual risk. Unresolved camera authentication,
unacceptable or insufficiently assessed exposure, or missing
approval means no-go. See the
[camera rotation procedure](SECURITY.md#27-camera-authentication).

## 23. Phase 10: Staged Installation

The proposed deployment approach uses a staged replacement
of the existing production checkout rather than an
uncontrolled in-place merge.

The detailed procedure must preserve the legacy installation,
including required private files and runtime information.

Build and validate the replacement Python environment at
its final intended path because virtual environment scripts
may contain absolute interpreter paths.

Do not assume that files removed from Git are unnecessary
for the existing production installation.

The final branch strategy, release identifier, directory
names, and cutover commands require explicit confirmation
during deployment preparation.

## 24. Phase 10: Controlled Cutover

The controlled cutover should:

- Suspend the affected production scheduler entry.
- Allow active production execution to finish.
- Prevent competing development execution.
- Preserve the previous installation and launcher.
- Install the approved release candidate.
- Validate final production configuration.
- Verify the production Python environment.
- Perform controlled production execution.
- Inspect published production images.
- Verify both enabled cameras.
- Confirm persistent state and notification behavior.
- Restore approved production scheduling.
- Verify subsequent unattended execution.

Preserve unrelated scheduled jobs and services.

Do not use destructive repository cleanup as a substitute
for an approved migration procedure.

## 25. Phase 10: Rollback

Rollback must be available when the replacement application
cannot meet agreed production acceptance requirements.

The rollback procedure must restore the appropriate
legacy installation, configuration, launcher, and schedule.
Validate currently authorized credentials before resuming legacy
execution. See [rollback limitations](DEPLOYMENT.md#38-rollback-limitations)
for credential-bearing backups.

Stop replacement application execution before restoring
legacy operation.

Verify subsequent legacy camera captures and website image
updates.

Restoring application code does not automatically restore
previously overwritten S3 objects.

Any restoration of published objects requires a separate
authorized procedure and suitable retained copies.

The current production S3 bucket has been recorded as
having object versioning disabled.

A known intermittent camera timeout does not automatically
establish that the replacement application is defective.

## 26. Phase 10: Post-Deployment Observation

After cutover, observe production operation for an agreed
period before declaring deployment complete.

A 48-to-72-hour initial observation period is proposed.

Review:

- Production image freshness.
- Both camera execution histories.
- Weather availability.
- AWS publication outcomes.
- Notification behavior.
- Scheduler execution.
- Raspberry Pi resource consumption.
- Unexpected errors and recovery behavior.
- Continued availability of rollback materials.

Record the final acceptance decision and any outstanding
issues.

Do not remove protected rollback materials merely because
the first production execution succeeds.

## 27. Phase 11A: Image Quality Improvements

Evaluate camera-specific image quality enhancements after
the production reliability milestone.

Potential adjustments include:

- White balance.
- Color correction.
- Brightness.
- Contrast.
- Saturation.
- Sharpening.

Prefer configurable per-camera settings rather than
hardcoded adjustments applied identically to every camera.

Evaluate representative daylight, cloudy, snowy, and
low-light images.

Preserve existing publication dimensions and compatibility
unless a separate format change is approved.

Benchmark processing duration and memory consumption on
the target Raspberry Pi.

Provide a configuration mechanism to disable enhancements.

## 28. Phase 11B: Park Patron Privacy

Evaluate automated person detection and image blurring
before public image publication.

The initial design should consider blurring detected
people rather than relying exclusively on face detection.

Evaluate:

- Detection accuracy.
- Small or distant people.
- Partially obscured people.
- Multiple people.
- Low-light and adverse weather conditions.
- False positive and false negative behavior.
- Processing duration and memory consumption.
- Model licensing and distribution.
- Privacy implications of retained original images.

A detection model cannot guarantee that every person will
be detected or that every published image is anonymous.

Do not describe automated blurring as guaranteed
anonymization.

The organization should approve the privacy objectives
and acceptable failure behavior before deployment.

A fail-closed publication policy is proposed for recognized
privacy processing failures. This means withholding an
affected image rather than automatically publishing the
unprocessed original.

The policy must also address previously published images,
diagnostics, temporary files, and notification behavior.

## 29. Phase 12A: Daylight-Aware Camera Scheduling

Evaluate suspending camera capture during unsuitable
nighttime conditions.

Calculate local sunrise and sunset using the park location,
local timezone, and calendar date.

Evaluate configurable offsets and civil twilight as
alternatives to fixed clock times.

Account for seasonal daylight changes and daylight saving
time transitions.

Allow camera-specific operating windows where appropriate.

An intentional nighttime suspension must not be recorded
as a camera capture failure or trigger a failure alert.

Review how rotation and persistent camera state should
represent intentionally suspended operation.

The implementation approach and astronomical calculation
library have not been selected.

## 30. Phase 12B: Nighttime Image Presentation

Continue useful weather updates when camera capture is
intentionally suspended.

Evaluate two presentation approaches:

- Retain the most recent acceptable daylight image.
- Display an approved generic or promotional image.

The initial proposed approach is to retain the last good
daylight image with a generic image available as a fallback.

Keep the image capture timestamp distinct from the time
of the displayed weather observation.

Do not imply that a retained daylight image is a current
live camera capture.

Consider retaining a processed base image without the
weather overlay so updated weather can be rendered without
repeatedly overlaying previously rendered text.

Preserve required publication object names and image
dimensions unless a separate change is approved.

Review privacy requirements for all retained images.

## 31. Phase 12C: Daylight Image Selection

An optional enhancement is to select a representative
high-quality daytime image for overnight presentation.

Potential selection criteria include:

- Image brightness.
- Contrast and sharpness.
- Weather visibility.
- Camera obstruction.
- Capture age.
- Privacy processing status.

The selection algorithm and retention requirements remain
undecided.

Avoid unnecessary long-term image retention.

This enhancement is not required for initial daylight-aware
operation.

## 32. Phase 13: Independent Monitoring Objectives

Develop an independent monitoring application that can
detect failures when the park Raspberry Pi or webcam
application cannot send its own notifications.

The initial proposal is a Docker-based application running
on the current administrator's home Mac mini.

The monitor should use available Tailscale connectivity and
Telegram notification capability.

Independent monitoring complements Phase 7 application
notifications rather than replacing them.

## 33. Phase 13: Proposed Architecture

```mermaid
flowchart LR
    subgraph Park[Dog Park infrastructure]
        E[East camera]
        N[North camera]
        P[Raspberry Pi]
        R[Starlink network]
        E --- P
        N --- P
        P --- R
    end

    subgraph External[Independent monitoring host]
        M[Mac mini Docker monitor]
    end

    R -. Tailscale .-> M
    S[Published S3 images] --> M
    M --> T[Telegram alerts]
    P --> T
```

The diagram represents a proposed logical monitoring
architecture, not verified network routing.

Direct access to the physical cameras from the external
monitor is not established merely because the Raspberry Pi
is reachable through Tailscale.

Camera-level diagnostics may require a restricted diagnostic
interface on the Raspberry Pi or separately approved
network routing.

Avoid exposing camera services directly to the public internet.

## 34. Phase 13: Monitoring Capabilities

Evaluate monitoring of:

- Raspberry Pi Tailscale reachability.
- Application execution freshness.
- Persistent camera status.
- Camera-specific image freshness.
- Shared current image freshness.
- Public image endpoint availability.
- Weather observation freshness.
- Scheduler operation.
- Raspberry Pi resource indicators.
- External monitor health.
- Notification delivery and recovery.

Differentiate host connectivity from application health.

A successful ping does not prove that the camera snapshot
service, scheduler, or publication workflow is healthy.

Likewise, an unavailable Tailscale connection does not
necessarily prove that the production webcam application
has stopped operating.

Combine independent observations where practical.

## 35. Phase 13: Monitoring Safety and Alerting

Use read-only monitoring operations wherever practical.

Avoid frequent active snapshot requests that could interfere
with scheduled camera capture.

Apply bounded timeouts, configurable monitoring intervals,
failure thresholds, and duplicate alert suppression.

Coordinate notification semantics with Phase 7 to avoid
unnecessary duplicate incident alerts.

Distinguish intentional maintenance and nighttime suspension
from unexpected failures.

Do not implement automatic equipment reboots or destructive
recovery actions without a separately reviewed design.

The monitor must not require unrestricted production AWS
write permissions.

## 36. Phase 13: Organizational Continuity

The administrator's personal Mac mini is a proposed initial
monitoring host, not an approved permanent organizational
dependency.

Document:

- Monitoring host ownership.
- Startup and restart behavior.
- Docker configuration.
- Private configuration requirements.
- Tailscale access requirements.
- Notification ownership.
- Backup and restoration procedures.
- Monitoring availability expectations.
- Migration to an alternative host.

A future organization-managed monitoring platform should
remain possible.

The monitor itself can fail because of host outages,
internet outages, credential problems, or software errors.

Independent monitoring reduces some failure dependencies
but does not eliminate all monitoring blind spots.

## 37. Optional Dedicated Development Raspberry Pi

A spare Raspberry Pi is available as a potential dedicated
development platform.

Evaluate using it for:

- Isolated development.
- Deployment rehearsal.
- Operating system upgrade rehearsal.
- Recovery and restoration testing.
- Resource benchmarking.
- Future image processing experiments.

A separate development host can reduce application resource
competition on the production Raspberry Pi.

However, a second Raspberry Pi does not automatically
eliminate competition for shared physical cameras or
shared network infrastructure.

The spare device's exact hardware capabilities, location,
network access, and configuration remain to be confirmed.

No additional hardware installation is authorized by this
roadmap.

## 38. Outstanding Camera Reliability Investigation

The east camera has experienced intermittent HTTP snapshot
read timeouts.

Successful network reachability checks and subsequent
successful snapshot requests have been observed.

The root cause remains unresolved.

Potential investigation areas include:

- Camera firmware and snapshot service behavior.
- Camera resource availability.
- Power over Ethernet connectivity.
- Camera cabling and switch ports.
- Simultaneous snapshot requests.
- Raspberry Pi resource competition.
- Remote development tooling overhead.
- Camera configuration differences.

Earlier observations suggested a possible relationship
between remote development tooling and system resource
consumption, but causation has not been established.

Camera hardware or firmware remains a plausible hypothesis,
not a confirmed diagnosis.

Prefer controlled diagnostics and change one relevant
variable at a time.

Record the evidence before replacing equipment or
modifying firmware.

## 39. Outstanding Security Work

Security work remains independent of feature development.

Outstanding items include:

- Assess repository access, historical exposure and remaining valid
  camera credentials under the [Phase 10 readiness plan](#22-phase-10-deployment-readiness).
- Review Git history remediation after addressing active credentials.
- Review current private file permissions.
- Reverify the restricted production AWS identity and permissions before cutover.
- Review public S3 access requirements.
- Review dependency security and supported software versions.
- Establish protected off-device backup procedures.
- Establish Board-controlled credential storage and test recovery access.
- Designate a backup administrator and document succession arrangements.
- Replace the production Pi's account-level GitHub key in Phase 10.
- Revisit formal GitHub Organization ownership after production stabilizes.

Historical private file presence is not proof of unauthorized
access or active credential compromise.

Nevertheless, potentially exposed credentials require
timely assessment and remediation according to risk.

Credential rotation and access revocation take precedence
over cosmetic repository history cleanup when exposure
requires immediate action.

See [Security](SECURITY.md) and [Handover](HANDOVER.md).

## 40. Additional Infrastructure Improvements

Evaluate infrastructure improvements separately from the
initial production deployment.

Potential work includes:

- Remote power recovery under the [Phase 10 readiness plan](#22-phase-10-deployment-readiness).
- Proposed spring flagpole camera relocation with safe physical access
  for authorized maintenance, credential rotation, and recovery.
- Network and equipment monitoring.
- Improved backup and restoration automation.
- Review of Raspberry Pi operating system upgrade options.
- Dependency version modernization.
- Additional network segmentation.
- Storage reliability improvements.
- Camera firmware maintenance.

Changes affecting physical equipment, production connectivity,
or operating system compatibility require independent
planning and rollback considerations.

Do not combine unrelated infrastructure changes with a
production application cutover unless necessary.

## 41. Prioritization Principles

Prioritize work according to:

1. Active security and privacy risks.
2. Production service reliability.
3. Recovery and operational continuity.
4. Completion of deployment prerequisites.
5. Administrator workload reduction.
6. Maintainability and organizational handover.
7. Image quality and presentation enhancements.

Reassess priorities when new incidents, security findings,
or organizational requirements arise.

The numbered roadmap is not a commitment to fixed dates.

## 42. Development Definition of Done

A development milestone is complete when all applicable
acceptance requirements have been satisfied.

### Requirements and implementation

- Requirements and intended behavior are documented.
- Implementation satisfies the approved scope.
- Configuration defaults and validation are appropriate.
- Development and production boundaries are preserved.
- Known limitations are explicitly recorded.
- Unrelated changes are excluded or separately approved.

### Testing and validation

- Appropriate unit tests are added or updated.
- Appropriate integration tests are added or updated.
- Failure and recovery paths are tested.
- The complete regression suite passes.
- Test failures, errors, skips, and expected failures are
  reviewed and explicitly justified where applicable.
- Python dependency validation passes.
- Resource consumption is reviewed where relevant.
- Live development validation is completed where applicable.

### Security and privacy

- Private configuration remains protected.
- Credentials are not committed or exposed in diagnostics.
- Environment isolation and permissions are reviewed.
- Security and privacy implications are evaluated.
- Outstanding risks are recorded and assigned appropriate
  remediation or acceptance decisions.

### Documentation

- New and modified Python definitions are documented.
- Existing docstrings remain accurate.
- Configuration examples are updated where required.
- Architecture documentation reflects material changes.
- Operational and troubleshooting instructions are updated.
- Deployment and rollback implications are documented.
- The roadmap and known issues are updated.

### Version control

- Git whitespace validation passes.
- Unexpected tracked and untracked changes are reviewed.
- Private and runtime files remain excluded.
- The intended changes are committed.
- The commit is pushed to the approved remote branch.
- Remote synchronization is verified.
- A milestone tag is created and pushed when appropriate.

An item may be marked not applicable only with a documented
reason.

Development completion does not itself authorize production
deployment.

## 43. Source Documentation Standard

Maintain complete documentation coverage for application
modules, classes, methods, functions, and nested functions.

Docstrings should describe:

- Purpose and responsibilities.
- Arguments and return values where applicable.
- Recognized exceptions.
- Side effects and state changes.
- Resource ownership.
- Configuration assumptions.
- Locking requirements.
- Security-sensitive behavior.
- Important limitations.

Use concise descriptions for simple definitions and more
detailed explanations for complex behavior.

Documentation must describe the actual implementation
rather than desired future behavior.

When performing documentation-only changes, compare
normalized executable ASTs against the validated baseline
and run appropriate regression tests.

AST comparison excludes docstrings and source location
metadata. It is not proof of absolute runtime equivalence.

## 44. Production Definition of Done

Production deployment is complete only after:

- The exact approved release candidate is identified.
- Deployment authorization is obtained.
- Production configuration and permissions are validated.
- Protected backups are available and verified.
- Rollback procedures are prepared and reviewed.
- Required security remediation is complete.
- Controlled production execution succeeds.
- Both enabled cameras are validated.
- Required S3 objects and website images are verified.
- Persistent state behaves correctly.
- Notifications operate as intended.
- Approved production scheduling is active.
- Subsequent unattended execution is verified.
- The agreed observation period is completed.
- Outstanding issues are reviewed.
- Deployment records and documentation are updated.
- The final production acceptance decision is recorded.

A successful Git push, automated test run, or single live
camera capture is insufficient by itself.

## 45. Milestone Acceptance Records

For each completed milestone, record:

| Field | Required information |
| --- | --- |
| Milestone | Phase identifier and description |
| Date | Completion or acceptance date |
| Scope | Approved changes |
| Baseline | Starting commit or release |
| Result | Accepted commit or release |
| Tests | Test counts and outcomes |
| Live validation | Applicable environment and observations |
| Documentation | Updated documents |
| Security | Findings and remediation status |
| Known issues | Outstanding limitations |
| Deployment | Not deployed, staged, or deployed |
| Rollback | Applicable recovery procedure |
| Acceptance | Responsible reviewer or administrator |

Do not include credentials or unnecessary private
information in milestone records.

## 46. Roadmap Maintenance

Review and update this document:

- At the completion of major milestones.
- Before production deployment.
- After significant operational incidents.
- When security or privacy requirements change.
- When infrastructure or account ownership changes.
- During administrator handover.

Preserve historical acceptance records through Git rather
than rewriting previous outcomes to match current plans.

Use the roadmap to distinguish completed work, approved
requirements, proposed enhancements, deferred work, and
unresolved issues.

## 47. Related Documentation

- [Project overview](../README.md)
- [Architecture](ARCHITECTURE.md)
- [Configuration](CONFIGURATION.md)
- [Infrastructure](INFRASTRUCTURE.md)
- [Operations](OPERATIONS.md)
- [Troubleshooting](TROUBLESHOOTING.md)
- [Deployment](DEPLOYMENT.md)
- [Security](SECURITY.md)
- [Administrator handover](HANDOVER.md)

## 48. Guiding Principles

Build a reliable system before adding optional complexity.

Protect production operation during development.

Prefer explicit configuration and predictable behavior.

Treat security, privacy, documentation, and recovery as
engineering requirements.

Validate changes using reproducible evidence.

Preserve organizational ownership and maintainability.

Do not declare a milestone complete until its applicable
acceptance requirements have been satisfied.
