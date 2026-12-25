# TENSORA 3D Studio Updater (`launcher_app`)

Stdlib-only GitHub Releases updater used by `Start-TENSORA-3D-Studio.cmd` and the in-app Settings panel (`POST /api/update/check`, `POST /api/update/apply`).

## Overview

- Checks `https://api.github.com/repos/DOGMA-Js/tensora-3d-studio/releases/latest` (HTTPS only, host allowlisted).
- Compares the latest semantic version against the local `VERSION` file.
- Never installs updates silently — requires explicit user confirmation (interactive console prompt in `Start-TENSORA-3D-Studio.cmd`, or explicit button click in the Studio Settings UI).
- Verifies downloaded ZIP archives against `SHA256SUMS.txt` before extracting.
- Protects user data (`jobs/`, `models/`, `.venv/`, `exports/`, `logs/`, `tmp/`, `runtime/`, `settings.json`, `.env`) and rolls back automatically if file replacement fails.
- Skips updates safely when `tmp/studio.lock` indicates a running Studio instance (the in-app updater shuts down Studio cleanly before applying and relaunching).

## CLI Usage

```powershell
# Check for a newer release
python launcher_app/updater.py --check

# Check and interactively prompt to apply if a newer release is available
python launcher_app/updater.py --apply --base-dir .

# Print current local version
python launcher_app/updater.py --current-version

# Apply a local release ZIP with SHA256SUMS.txt verification (offline test)
python launcher_app/updater.py --apply --zip TENSORA-3D-Studio-1.0.1.zip --sums SHA256SUMS.txt --base-dir . --new-version 1.0.1
```

To skip the startup update check when launching via `Start-TENSORA-3D-Studio.cmd`, set `TENSORA_SKIP_UPDATE_CHECK=1`.

## Tests

```powershell
python -m unittest tests/test_updater.py -v
```
