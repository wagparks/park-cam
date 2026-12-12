# Application Architecture

## 1. Purpose and scope

This document describes the redesigned park-cam
application on the develop branch following Phase 6.

It does not describe the legacy production application
in its entirety.

The architecture prioritizes reliability, predictable
behavior, resource efficiency, maintainability, and
safe recovery from equipment and service failures.

## 2. Design principles

- Configuration-driven behavior.
- Separation of module responsibilities.
- One camera per application execution.
- Persistent and recoverable camera state.
- Bounded network timeouts and retries.
- Explicit resource management.
- Preservation of previously published images.
- Development and production isolation.
- Automated regression testing.
- Minimal operational complexity.

## 3. System context

The application runs on a Raspberry Pi at
Whitefish Dog Park.

It communicates with local network cameras,
retrieves observations from a weather API,
and publishes processed JPEG images to Amazon S3.

The Squarespace website retrieves published images
from Amazon S3 rather than directly from the
Raspberry Pi.

This allows previously published images to remain
available during temporary park connectivity or
equipment failures.

```mermaid
flowchart LR
    East[East camera] --> Pi[Raspberry Pi]
    North[North camera] --> Pi
    Weather[Weather API] --> Pi
    Pi --> S3[Amazon S3]
    S3 --> Website[Squarespace website]
    Admin[Authorized administrator] -. Tailscale .-> Pi
    GitHub[GitHub repository] -. Deployment .-> Pi
```

The Raspberry Pi does not need to expose a local
web server to publish webcam images.

Local web publishing was removed from the redesigned
application during Phase 6H.

## 4. Execution model

The application is designed for periodic execution
by an external scheduler.

Each execution selects and attempts one enabled
camera.

The application exits after completing the attempt.
It is not a continuously running Python service.

The existing production scheduler runs every five
minutes. Scheduled execution of the redesigned
application will be established in Phase 8.

With a five-minute schedule and two enabled cameras,
each camera would normally be attempted every
ten minutes.

For N enabled cameras and a scheduling interval
of T minutes, the nominal interval between attempts
for an individual camera is N multiplied by T.

Actual successful image updates may be less frequent
because of failures, skipped executions, or
scheduler interruptions.

## 5. Application workflow

```mermaid
flowchart TD
    A[Start application] --> B[Validate configuration]
    B --> C{Acquire application lock}
    C -->|Already occupied| D[Skip execution]
    C -->|Acquired| E[Initialize logging]
    E --> F[Load camera configuration]
    F --> G[Load and recover persistent state]
    G --> H[Clean orphaned weather cache files]
    H --> I[Select next enabled camera]
    I --> J[Record and persist attempt]
    J --> K[Capture camera image]
    K --> L[Retrieve weather observations]
    L --> M[Process and encode image]
    M --> N{AWS publishing enabled}
    N -->|Yes| O[Publish camera-specific image]
    O --> P[Publish current image]
    N -->|No| Q[Record successful processing]
    P --> Q
    K -->|Failure| R[Record failure]
    M -->|Failure| R
    O -->|Failure| R
    P -->|Failure| S[Record partial publication]
    Q --> T[Persist state and release lock]
    R --> U[Persist failure and release lock]
    S --> U
    T --> V[Exit successfully]
    U --> W[Exit with error]
```

This diagram describes the normal execution path
and principal operational failure paths.

Configuration, locking, and state persistence
errors can also terminate execution.

Weather retrieval failures normally result in
cached or unavailable weather observations rather
than terminating camera processing.

## 6. Module responsibilities

### applicationConfig.py

Centralizes application configuration loading,
validation, environment checks, and runtime
path protection.

Responsibilities:

- Load application configuration.
- Validate development and production settings.
- Validate subsystem configuration.
- Normalize runtime file paths.
- Reject conflicting protected file paths.
- Prevent unsupported features from being enabled.

Configuration validation occurs before normal
camera processing begins.

### genImageToAws.py

The application entry point and orchestration layer.

Responsibilities:

- Coordinate application execution.
- Acquire and release the application lock.
- Initialize logging.
- Load camera configuration and persistent state.
- Select the next camera.
- Persist the attempt before image acquisition.
- Coordinate capture, weather, processing, and AWS.
- Record successful or failed execution.
- Return a nonzero exit status for application errors.

Subsystem-specific implementation details belong
in their respective modules.

### cameraManager.py

Manages camera configuration and selection.

Responsibilities:

- Load camera configuration.
- Validate camera names and publishing destinations.
- Validate source dimensions and crop coordinates.
- Determine which cameras are enabled.
- Select the next camera in configuration order.

Additional cameras can be introduced through
configuration without changing the rotation code.

AWS permissions and website integration may also
require changes when adding cameras.

### cameraState.py

Maintains persistent camera execution history.

Responsibilities:

- Initialize and validate camera state.
- Synchronize state with camera configuration.
- Migrate legacy camera rotation information.
- Record attempts, successes, and failures.
- Track consecutive and cumulative failures.
- Recover interrupted attempts.
- Preserve corrupted state for investigation.
- Remove orphaned state temporary files.
- Persist state using atomic file replacement.

Camera state is operational data and is not
committed to Git.

### getSnapshot.py

Acquires images from network cameras.

Responsibilities:

- Request camera snapshots using HTTP Digest
  authentication.
- Apply connection and read timeouts.
- Retry unsuccessful capture attempts.
- Validate JPEG format and source dimensions.
- Return validated image bytes.

The capture module does not publish images,
modify persistent camera state, or manage
camera rotation.

### getWeather.py

Retrieves and normalizes weather observations.

Responsibilities:

- Retrieve observations from the weather API.
- Validate required observation fields.
- Convert measurements into display units.
- Determine observation freshness.
- Maintain a persistent weather cache.
- Recover from temporary weather service failures.
- Return unavailable weather information when
  no acceptable observations exist.

Weather availability is not a prerequisite for
publishing a valid camera image.

### imageProcessor.py

Transforms captured images into website-ready JPEGs.

Responsibilities:

- Validate image processing configuration.
- Decode the captured image.
- Crop and resize the image.
- Convert to the required color format.
- Apply park branding.
- Apply capture timestamp and weather overlays.
- Encode the final JPEG.
- Release temporary image resources.

The final image is returned as bytes rather than
written to a shared intermediate image file.

### publishToAws.py

Publishes validated images to Amazon S3.

Responsibilities:

- Validate AWS configuration.
- Enforce environment-specific publishing settings.
- Validate image format and dimensions.
- Create and close the S3 client.
- Apply bounded retry policies.
- Publish camera-specific and current images.
- Report confirmed partial publication.

AWS publishing does not select cameras or
directly modify persistent camera state.

### parkLock.py

Prevents overlapping application executions.

Responsibilities:

- Validate lock configuration.
- Acquire an exclusive nonblocking file lock.
- Report when another execution holds the lock.
- Release resources when execution completes.

The operating system releases the lock when the
owning process terminates.

The lock file itself remains on disk.

### parkLogging.py

Provides centralized application logging.

Responsibilities:

- Configure logging severity.
- Create console and rotating file handlers.
- Apply consistent log formatting.
- Avoid duplicate handlers during repeated setup.

Application logs are maintained separately for
development and production.

## 7. Camera rotation

Camera selection uses round-robin rotation based
on the configured camera order.

Only enabled cameras are eligible for selection.

The last attempted camera determines which camera
is selected next.

Rotation deliberately advances after a failed
attempt rather than waiting for the failed camera
to recover.

Example with two enabled cameras:

| Execution | Camera | Result |
| --- | --- | --- |
| 1 | East | Success |
| 2 | North | Success |
| 3 | East | Failure |
| 4 | North | Success |
| 5 | East | Success |

This prevents an unavailable camera from blocking
updates from otherwise healthy cameras.

The camera configuration is not limited to the
two currently installed cameras.

## 8. Persistent camera state

The default state file is:

    runtime/cameraState.json

The state format is versioned.

Global state records:

- Last attempted camera.
- Last successful camera.
- Last successfully published camera.

Individual camera records include:

- Last attempt timestamp.
- Last success timestamp.
- Last AWS success timestamp.
- Total attempts.
- Total successes.
- Total failures.
- Consecutive failures.
- Current status.
- Last error classification.

Supported camera statuses include:

- never_attempted
- in_progress
- success
- failure
- partial_failure
- interrupted

State timestamps use UTC.

A successful attempt resets the consecutive
failure counter without erasing historical
failure totals.

A successful processing-only execution does not
advance the last AWS success timestamp.

## 9. Interrupted execution recovery

The application records and persists the selected
camera attempt before beginning image capture.

If execution terminates unexpectedly, the state
may retain an in_progress status.

The next execution recovers that interrupted
attempt, records the failure, and continues
camera rotation.

State persistence uses temporary files, file
synchronization, atomic replacement, and
directory synchronization.

Corrupted state is preserved separately before
replacement with newly initialized state.

Historical statistics may be lost when corrupted
state must be rebuilt.

Unsupported state versions are not silently
replaced.

Atomic file replacement improves resilience but
does not guarantee recovery from every possible
storage or hardware failure.

## 10. Weather resilience

Weather observations are classified according
to their availability and freshness.

Default thresholds:

| Setting | Default |
| --- | --- |
| Fresh observation age | 10 minutes |
| Maximum acceptable observation age | 60 minutes |
| Connection timeout | 5 seconds |
| Read timeout | 10 seconds |
| Maximum attempts | 3 |
| Retry delay | 2 seconds |

The application prefers acceptable current API
observations but can use valid cached observations
when the weather service is unavailable.

An older API observation does not replace a newer
acceptable cached observation.

Stale observations are identified as such.

When no acceptable weather observation exists,
the camera image can still be processed and
published with weather marked unavailable.

The default weather cache is:

    runtime/lastWeather.json

## 11. Image processing contract

The current cameras provide 3840 x 2160 images.

The default crop is:

    [384, 216, 3456, 1944]

Crop coordinates follow the Pillow convention:

    [left, upper, right, lower]

The final output is:

| Property | Value |
| --- | --- |
| Width | 1024 pixels |
| Height | 768 pixels |
| Aspect ratio | 4:3 |
| Color format | RGB |
| File format | JPEG |
| Default JPEG quality | 90 |
| Resize algorithm | LANCZOS |

Source dimensions and crop coordinates are
configurable per camera.

The existing 4:3 output format is deliberately
preserved for compatibility with the park
website and external image consumers.

Resizing a 16:9 crop to 4:3 changes its proportions.
This is an intentional compatibility decision.

The application performs its processing pipeline
in memory and encodes the final JPEG once.

Temporary Pillow image resources are explicitly
released.

## 12. AWS publishing contract

Each successful publishing execution updates
two S3 objects:

1. The selected camera's specific image.
2. The shared current image.

Current object names:

    images/currentImageEast.jpeg
    images/currentImageNorth.jpeg
    images/currentImage.jpeg

The shared current image represents the most
recent image published to that object.

A successful update of one camera does not
overwrite another camera's specific image.

The two S3 uploads are separate operations,
not an atomic transaction.

If the first upload succeeds and the second
fails, the application records partial publication.

Previously published images are not deleted
when capture or processing fails.

A network timeout can leave uncertainty about
whether S3 accepted an upload. Confirmed upload
results and actual object contents may therefore
require separate verification.

## 13. Environment isolation

Development and production have separate:

- Git working directories.
- Application configuration.
- Camera configuration files.
- Runtime state.
- Application locks.
- Weather caches.
- Logs.
- AWS publishing destinations.

Development publishing uses a dedicated AWS
profile and development bucket.

Application configuration checks and AWS IAM
permissions provide complementary protections
against accidental production publishing.

Development and production currently share the
physical Raspberry Pi, cameras, and network.

They also run under the same operating system
user account.

Consequently, environment separation is an
operational safeguard rather than a complete
security or resource isolation boundary.

Automated tests normally run on a separate
development computer.

## 14. Failure handling

| Failure | Intended application behavior |
| --- | --- |
| Invalid configuration | Stop before normal processing |
| Lock already occupied | Skip execution |
| Camera timeout | Retry, then record failure |
| Invalid camera JPEG | Reject and retry capture |
| Weather API unavailable | Use acceptable cache or unavailable status |
| Image processing error | Record failure without publishing |
| Retryable AWS error | Retry within configured policy |
| Nonretryable AWS error | Record publishing failure |
| Partial AWS publication | Record partial failure |
| Interrupted execution | Recover on next execution |
| Corrupted camera state | Preserve and rebuild state |
| Unsupported state version | Stop without replacing state |
| State persistence failure | Stop rather than continue with unreliable state |

Failure information should identify the affected
subsystem without exposing credentials.

## 15. Resource management

The Raspberry Pi has limited memory and storage.

The application therefore:

- Processes one camera at a time.
- Prevents overlapping executions within an
  environment.
- Closes HTTP responses.
- Closes AWS clients.
- Explicitly releases Pillow image resources.
- Avoids shared intermediate image files.
- Uses rotating application logs.
- Cleans recognized orphaned temporary files.

Application logs use a five MiB rotation threshold
and retain up to five rotated log files.

Persistent lock files must not be deleted as a
routine cleanup operation.

The application uses network connection and read
timeouts, but does not currently enforce a single
hard deadline for the entire execution.

## 16. Automated validation

The Phase 6 baseline contains 626 automated tests,
including 38 end-to-end integration tests.

Coverage includes:

- Configuration validation.
- Environment safeguards.
- Camera configuration and rotation.
- Persistent state transitions.
- Interrupted execution recovery.
- Camera capture retries.
- Weather caching and fallback.
- Image processing and resource management.
- AWS retries and partial publication.
- Application locking.
- Logging.
- Repeated integrated application execution.

The end-to-end tests use temporary directories,
synthetic camera images, simulated HTTP responses,
and mocked AWS services.

They include guards against unintended network
access.

Automated testing complements, but does not
replace, validation against actual park equipment.

## 17. Phase 6 live validation

Live development validation was completed on
December 8, 2026.

Results:

| Validation | Result |
| --- | --- |
| Full Raspberry Pi regression suite | 626 passed |
| East camera attempts | 4 |
| East camera successes | 2 |
| East camera historical failures | 2 |
| East camera final consecutive failures | 0 |
| North camera attempts | 4 |
| North camera successes | 4 |
| North camera final consecutive failures | 0 |
| Development S3 images | Verified |
| Application lock | Released |
| Orphaned temporary files | None |
| Production commit, script and schedule | Unchanged |

The east camera experienced intermittent HTTP
snapshot timeouts during live testing.

The application correctly recorded failures,
continued camera rotation, preserved existing
published images, and recovered on a subsequent
successful attempt.

The underlying cause of the camera timeouts
has not been established.

## 18. Architectural limitations

The following limitations are acknowledged:

- Development and production share physical
  infrastructure.
- AWS image uploads are not transactional.
- AWS publication and local state persistence
  are not a single transaction.
- Network timeouts are not an overall execution
  deadline.
- State corruption recovery may reset statistics.
- Corrupted state backups require a future
  retention policy.
- Automated tests do not establish indefinite
  unattended reliability.
- Existing dependency versions require future
  security and compatibility review.
- The east camera timeout root cause remains
  unresolved.

### Telegram notification architecture

The redesigned application implements per-camera failure
and recovery notifications through the Telegram Bot API.

The application records consecutive unsuccessful camera
cycles and persistent notification state in cameraState.json.
The default failure threshold is two consecutive failures.

Notification delivery is separate from image publication.
Known retryable delivery failures may be retried, while
ambiguous delivery outcomes are recorded without automatic
resending. Exactly-once delivery is not guaranteed.

Development and production use environment-specific message
prefixes and separately configured private destinations.
Telegram is disabled by default.

Independent monitoring remains necessary to detect complete
Raspberry Pi, power, connectivity, or scheduling outages.

## 19. Future architecture

Planned enhancements include:

- Unattended scheduled development validation.
- Controlled production deployment.
- Per-camera image color correction.
- Privacy-oriented image processing.
- Daylight-aware image collection.
- Continued weather updates during darkness.
- Independent remote infrastructure monitoring.

These are planned capabilities, not features
implemented in the Phase 6 baseline.

Future architectural changes should update this
document and include appropriate automated and
operational validation.
