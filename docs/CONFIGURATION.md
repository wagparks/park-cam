# Application Configuration Guide

## 1. Purpose

This guide describes the configuration of the
redesigned Whitefish Dog Park webcam application
following Phase 6.

The application is designed to support changes
to cameras, image processing, weather retrieval,
and publishing without requiring routine changes
to Python source code.

See ARCHITECTURE.md for the application design.

## 2. Configuration files

| File | Purpose | Tracked in Git |
| --- | --- | --- |
| config.example.json | Application configuration template | Yes |
| .webcamData.example.json | Camera configuration template | Yes |
| config.json | Operational application configuration | No |
| .webcamData.json | Operational camera configuration and credentials | No |
| .weatherStationData.json | Weather API configuration and credentials | No |
| requirements.txt | Python dependency versions | Yes |

The example files provide starting configurations.

Operational configuration files must be maintained
separately for each environment.

Never commit operational credentials to Git.

JSON files require valid JSON syntax, including
double-quoted strings, lowercase boolean values,
and no trailing commas or comments.

## 3. Environment configuration

The environment setting determines which application
directory and AWS publishing destination are permitted.

| Setting | Development | Production |
| --- | --- | --- |
| environment | development | production |
| Checkout directory name | park-cam-dev | park-cam |
| AWS bucket | whitefish-dog-park-cam-dev | whitefish-dog-park-cam |
| AWS profile | dogpark-dev | Authorized production profile |
| AWS publishing | Optional | Required |
| Application locking | Required | Required |

The application validates the checkout directory name
against the configured environment.

Renaming a checkout directory can therefore prevent
application execution.

The production AWS profile must not be dogpark-dev.

The actual production profile must be confirmed
during production deployment.

AWS configuration is validated even when AWS
publishing is disabled.

These rules describe the redesigned application,
not the legacy production implementation.

## 4. AWS configuration

The aws section controls image publishing.

| Parameter | Development template | Description |
| --- | --- | --- |
| profile | dogpark-dev | Named AWS credentials profile |
| region | us-east-2 | AWS region |
| bucket | whitefish-dog-park-cam-dev | Publishing destination |
| enabled | true | Enable AWS publishing |
| connect_timeout | 5 | Connection timeout in seconds |
| read_timeout | 15 | Read timeout in seconds |
| max_attempts | 3 | Maximum application upload attempts |
| retry_delay | 2 | Initial retry delay in seconds |
| max_retry_delay | 10 | Maximum retry delay in seconds |

Timeout and retry settings must be positive integers.

The maximum retry delay must not be less than
the initial retry delay.

The application uses increasing delays between
retryable upload failures.

Permanent authorization and configuration failures
should not be repeatedly retried.

Development publishing requires the dedicated
development AWS profile and bucket.

AWS credentials are maintained outside the
application repository.

Disabling AWS publishing allows development image
processing without uploading images.

Disabling AWS does not disable camera capture,
weather retrieval, or local state updates.

## 5. Application locking

The locking section prevents overlapping executions.

| Parameter | Default | Description |
| --- | --- | --- |
| enabled | true | Enable application locking |
| lock_file | runtime/park-cam.lock | Persistent lock file |

The main application requires locking to be enabled.

If another execution holds the lock, the new
execution skips processing.

The presence of the lock file does not indicate
that an application is currently running.

The operating system manages lock ownership.

Do not delete the lock file to resolve a suspected
application problem.

Development and production must use separate
lock files.

## 6. Logging configuration

The logging section controls application log severity.

Supported levels:

- DEBUG
- INFO
- WARNING
- ERROR
- CRITICAL

The application default is INFO.

The development template uses DEBUG to provide
additional diagnostic information.

The application accepts case-insensitive level
names and normalizes them to uppercase.

Logs are written to the console and to:

    logs/park-cam.log

The log file rotates at approximately five MiB,
with up to five rotated files retained.

DEBUG logging is useful during development and
troubleshooting.

INFO is the recommended initial production setting,
subject to confirmation during deployment.

## 7. Weather configuration

The weather section controls retrieval, validation,
and caching of weather observations.

| Parameter | Default | Description |
| --- | --- | --- |
| enabled | true | Enable weather retrieval |
| connect_timeout | 5 | Connection timeout in seconds |
| read_timeout | 10 | Read timeout in seconds |
| max_attempts | 3 | Maximum retrieval attempts |
| retry_delay | 2 | Delay between attempts in seconds |
| max_fresh_age_minutes | 10 | Fresh observation age threshold |
| max_cache_age_minutes | 60 | Maximum acceptable observation age |
| cache_file | runtime/lastWeather.json | Persistent weather cache |

The application validates weather settings even
when weather retrieval is disabled.

The maximum acceptable observation age must
not be less than the fresh observation threshold.

The application can continue processing camera
images when weather observations are unavailable.

Disabling weather retrieval is different from
disabling the weather overlay.

Weather retrieval controls access to observations.

The weather overlay setting controls whether
weather information is displayed on the image.

## 8. Weather API credentials

Weather API connection information is stored in:

    .weatherStationData.json

The application expects a dataRequestEndPoint
field containing the weather API request URL.

Example structure using a nonfunctional placeholder:

```json
{
    "dataRequestEndPoint": "https://example.invalid/weather"
}
```

The actual endpoint may contain authentication
information.

Treat the entire endpoint as sensitive.

Do not include it in Git commits, screenshots,
support requests, or shared diagnostic output.

There is currently no tracked weather credential
template.

## 9. Camera state configuration

The camera_state section controls persistent
camera rotation and execution history.

| Parameter | Default | Description |
| --- | --- | --- |
| file | runtime/cameraState.json | Versioned camera state |
| legacy_file | lastImage.txt | Legacy camera rotation information |

The two paths must be different.

The legacy file is used to initialize rotation
when appropriate during migration.

The redesigned application maintains its operational
history in the versioned camera state file.

Do not manually edit camera state as part of
routine camera configuration changes.

Removing or resetting state can affect camera
rotation and historical failure statistics.

Preserve state before undertaking recovery or
migration procedures.

## 10. Runtime path protection

Relative runtime paths are resolved against the
application directory.

Absolute paths are also supported.

The application checks for conflicting paths among:

- Application lock.
- Weather cache.
- Camera state.
- Legacy camera state.

Runtime paths must not resolve to protected
configuration files, credential files, Python
source files, or the primary application log.

Existing runtime paths must refer to files rather
than directories.

These safeguards prevent common accidental file
collisions.

They are not a complete filesystem security
boundary.

Keep development and production runtime paths
separate.

## 11. Image processing configuration

The image_processing section controls the
common output image format.

| Parameter | Default | Description |
| --- | --- | --- |
| output_width | 1024 | Output width in pixels |
| output_height | 768 | Output height in pixels |
| jpeg_quality | 90 | JPEG encoding quality |
| font_path | Platform-dependent | Font used for image overlays |

Output dimensions must be integers from 1 to 4096.

JPEG quality must be an integer from 1 to 95.

The configured font file must exist.

The font is required for the capture timestamp
even when optional overlays are disabled.

The Raspberry Pi template uses:

    /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf

A macOS installation may use a different font path.

Configure the actual installed font location
for each development computer.

The existing 1024 x 768 output dimensions should
be preserved unless website and external image
consumer compatibility has been evaluated.

## 12. Park branding

The image_processing.watermark section controls
the park branding overlay.

| Parameter | Description |
| --- | --- |
| enabled | Enable park branding |
| title | Primary branding text |
| subtitle | Secondary branding text |

Current branding:

    Whitefish Montana Dog Park

    www.whitefishdogpark.org. Instagram: @whitefishdogpark

The enabled setting must be a JSON boolean.

The title and subtitle must be nonempty strings.

Changes to branding should be visually validated
against images from every configured camera.

## 13. Weather overlay

The image_processing.weather_overlay section
contains an enabled boolean setting.

The default is true.

The overlay displays available weather observations
and identifies stale or unavailable weather
information as appropriate.

The image capture timestamp is maintained
independently of the optional weather overlay.

## 14. Telegram configuration

Telegram alerts are disabled by default. Either environment
may explicitly enable notifications in its private `config.json`
after verifying the intended Telegram destination.

Use separate private groups:

- Development: WAG Park - Development
- Production: WAG Park - Production

Production activation requires an explicit deployment decision
and verification of the destination before scheduled execution.

| Setting | Default | Purpose |
| --- | --- | --- |
| `enabled` | `false` | Enables alerts in the configured environment |
| `failure_threshold` | `2` | Consecutive unsuccessful cycles for an enabled camera |
| `bot_token` | | Required when enabled. Keep it in private configuration |
| `chat_id` | | Required when enabled. Use the numeric ID of the intended environment's chat |

Messages carry a `[DEVELOPMENT]` or `[PRODUCTION]` prefix
derived from the validated application environment.

A recovery alert follows a previously confirmed failure alert.
Additional failures during an already reported incident do not
generate another confirmed failure notification.

Delivery attempts are limited to three per notification.
Known retryable failures respect the applicable retry delay.
An uncertain delivery is recorded for review and is not
automatically resent. Exactly-once delivery is not guaranteed.

Environment labeling does not independently verify that a
configured chat ID belongs to the intended group. Verify
destination routing before activation.

Keep real tokens and chat IDs out of tracked files and
shared diagnostics.

## 15. Camera configuration

The .webcamData.json file contains a JSON array
of camera configuration objects.

Camera order determines round-robin rotation order.

Example using nonfunctional credentials and a
documentation-only IP address:

```json
[
    {
        "name": "east",
        "enabled": true,
        "userid": "YOUR_CAMERA_USERNAME",
        "password": "YOUR_CAMERA_PASSWORD",
        "ipAddress": "192.0.2.10",
        "awsUploadImageName": "images/currentImageEast.jpeg",
        "image": {
            "sourceWidth": 3840,
            "sourceHeight": 2160,
            "crop": [384, 216, 3456, 1944]
        }
    }
]
```

Do not use these placeholder credentials or
addresses for operational equipment.

## 16. Camera parameter reference

| Parameter | Required | Description |
| --- | --- | --- |
| name | Yes | Unique camera identifier |
| enabled | No | Defaults to true |
| userid | Yes | Camera authentication username |
| password | Yes | Camera authentication password |
| ipAddress | Yes | Camera network address |
| awsUploadImageName | Yes | Camera-specific S3 object key |
| image | No | Per-camera image settings |

Camera names:

- Must contain 1 to 64 characters.
- Must begin with an ASCII letter or digit.
- May subsequently contain letters, digits,
  underscores, or hyphens.
- Must be unique regardless of capitalization.

Camera usernames, passwords, and addresses
must be nonempty strings.

The address is not independently verified as
reachable during configuration validation.

Camera configuration validation does not establish
that authentication credentials are correct.

Disabled cameras must still have valid
configuration entries.

At least one camera must be configured and enabled.

## 17. Camera publishing destinations

Camera-specific AWS object names must:

- Begin with images/.
- Have a filename beginning with a letter or digit.
- Use only letters, digits, underscores, and
  hyphens before the extension.
- End with the lowercase .jpeg extension.
- Be unique among configured cameras.

The following object is reserved for the shared
current image:

    images/currentImage.jpeg

It must not be assigned as a camera-specific
publishing destination.

Current camera-specific objects:

    images/currentImageEast.jpeg
    images/currentImageNorth.jpeg

Preserve these object names when replacing existing
cameras unless website integration changes are
also planned.

## 18. Per-camera image configuration

| Parameter | Default | Description |
| --- | --- | --- |
| sourceWidth | 3840 | Expected snapshot width |
| sourceHeight | 2160 | Expected snapshot height |
| crop | [384, 216, 3456, 1944] | Source crop coordinates |

Source dimensions must be positive integers.

Crop coordinates must contain four integers:

    [left, top, right, bottom]

The crop must have positive width and height
and remain within the source image dimensions.

Unknown fields within the camera image
configuration are rejected.

The default crop assumes a 3840 x 2160 source.

When changing source dimensions, explicitly
configure appropriate crop coordinates.

The camera capture module validates the actual
snapshot dimensions against these settings.

The output dimensions remain controlled by the
common image_processing configuration.

## 19. Adding a camera

Use the following procedure:

1. Install and configure the camera.
2. Verify network connectivity.
3. Confirm that snapshot retrieval is supported.
4. Determine the actual snapshot dimensions.
5. Back up the operational camera configuration.
6. Add a new camera entry in development.
7. Assign a unique camera name.
8. Assign a unique camera-specific S3 object key.
9. Configure source dimensions and crop.
10. Update development AWS permissions if required.
11. Validate the configuration.
12. Test camera capture and image appearance.
13. Verify development S3 publishing.
14. Confirm camera rotation and state tracking.
15. Plan website integration and production changes.

No Python rotation code changes should be required
for an additional compatible camera.

A different camera manufacturer or snapshot API
may require changes to the capture module.

Adding cameras increases the interval between
attempts for each camera when the scheduler
interval remains unchanged.

## 20. Replacing an existing camera

When replacing a camera in the same location,
normally preserve:

- Camera name.
- Camera-specific AWS object key.
- Position in the configured camera order.

Update the network address, authentication
credentials, source dimensions, and crop
as necessary.

Preserving the camera name also preserves its
association with existing camera state.

Historical statistics may therefore include
attempts from the previous physical camera.

Record the equipment replacement date in the
private infrastructure inventory.

Validate the replacement in development before
changing production.

## 21. Disabling a camera

To temporarily remove a camera from rotation,
set its enabled field to false.

Do not disable every configured camera.

A disabled camera remains in the configuration
and retains its historical state.

Its previously published S3 image is not
automatically removed.

The website may therefore continue displaying
an older image from that camera.

Re-enable the camera by setting enabled to true
after resolving the equipment problem.

Camera removal and website image removal are
separate operational activities.

## 22. Safe local development

A local development checkout can run automated
tests without access to operational equipment.

For a local configuration:

- Use the park-cam-dev directory name.
- Set environment to development.
- Retain the development AWS profile and bucket.
- Disable AWS publishing when not required.
- Disable weather retrieval when not required.
- Enable Telegram only for approved development testing and verified destinations.
- Keep application locking enabled.
- Configure a locally installed font.
- Use placeholder camera configuration for
  simulated testing.

Do not execute the live application against
placeholder camera addresses.

Disabling AWS and weather does not make live
application execution entirely offline.

Use the automated test suite for simulated
offline validation.

## 23. Read-only configuration validation

The following command validates application
and camera configuration without executing
the normal webcam processing workflow.

Run from the appropriate checkout with its
Python virtual environment activated.

```bash
python - <<'PY'
from pathlib import Path

from applicationConfig import loadValidatedApplicationConfig
from cameraManager import loadCameraConfigurations

config = loadValidatedApplicationConfig()

cameras = loadCameraConfigurations(
    Path.cwd() / ".webcamData.json"
)

print("Environment:", config["environment"])
print("AWS enabled:", config["aws"]["enabled"])
print("Weather enabled:", config["weather"]["enabled"])
print("Configured cameras:", len(cameras))

for camera in cameras:
    print(
        camera["name"],
        "enabled:", camera["enabled"],
        "object:", camera["awsUploadImageName"]
    )

print("PASS: Application and camera configuration")
PY
```

This validation does not retrieve camera images,
contact AWS, retrieve weather observations,
or modify persistent camera state.

It does not establish that operational credentials,
network connectivity, or AWS permissions are valid.

It intentionally avoids displaying camera
passwords, network addresses, and weather
API credentials.

## 24. Configuration file protection

Operational configuration files should be
accessible only to authorized administrators
and the application account.

Recommended file permissions on macOS and Linux:

    600

Recommended permissions for private configuration
and runtime directories:

    700

Keep protected backups of operational configuration.

Do not store backups containing credentials in
tracked repository locations.

Git ignore rules are safeguards against accidental
tracking, not encryption or access control.

Previously tracked credentials may remain in
Git history even after removal from current
tracking.

## 25. Configuration change checklist

Before changing operational configuration:

- Confirm the intended environment.
- Preserve a protected configuration backup.
- Review the relevant configuration rules.
- Make the smallest necessary change.
- Validate JSON syntax and application settings.
- Test in development.
- Verify camera rotation and image appearance.
- Verify the intended AWS destination.
- Review logs and persistent state.
- Record the operational change.
- Update documentation when appropriate.

Production changes must follow the deployment
and rollback procedures.

## 26. Source of truth

Configuration behavior is implemented in:

- applicationConfig.py
- cameraManager.py
- cameraState.py
- getWeather.py
- imageProcessor.py
- parkLock.py
- publishToAws.py

When configuration behavior changes, update the
source code, configuration templates, automated
tests, and this guide together.

The configuration validators are the authoritative
implementation of supported settings.

This guide describes the Phase 6 development
baseline as of December 8, 2026.
