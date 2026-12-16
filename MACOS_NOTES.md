# FlareSolverr on macOS — Local Headless Configuration

This branch preserves the macOS-specific changes used on John’s Mac Studio to run FlareSolverr as a user service without Xvfb, XQuartz, visible Chrome windows, or a root helper.

## Current working state

- Repository: `/Users/john/GitHub/FlareSolverr`
- Branch: `john/macos-headless-fixes`
- Service label: `org.flaresolverr`
- LaunchAgent: `~/Library/LaunchAgents/org.flaresolverr.plist`
- Listener: `127.0.0.1:8191`
- FlareSolverr version last tested: `3.5.2`
- Python version last observed: `3.14.8`
- Browser: Google Chrome
- Browser mode: native Chrome headless mode
- Last verified working: `2026-12-03`

## Why this branch exists

Older macOS setups used Xvfb from XQuartz. Xvfb required `/tmp/.X11-unix` to exist with suitable permissions, so a root LaunchDaemon named `com.johnprokos.mkdirX11` created that directory at startup.

That workaround is no longer used. The current branch runs Chrome in native headless mode on macOS and does not require:

- Xvfb
- XQuartz at runtime
- `/tmp/.X11-unix`
- a root FlareSolverr process
- the old `com.johnprokos.mkdirX11` LaunchDaemon

The obsolete LaunchDaemon was removed after confirming that FlareSolverr could complete a real browser request without it.

## Local source changes

The macOS-specific changes are in `src/utils.py` and `src/undetected_chromedriver/patcher.py`.

They are intended to:

- use native Chrome headless mode on macOS;
- avoid starting Xvfb on macOS;
- prevent Chrome windows from appearing or flashing;
- keep Chrome out of the Dock;
- prefer standard macOS Chrome application paths;
- read the Chrome version from the application bundle `Info.plist` when possible;
- fall back to the browser binary’s `--version` output only when necessary;
- select the native `mac-arm64` ChromeDriver on Apple Silicon;
- ad-hoc sign the driver after patching its binary;
- preserve upstream behavior on Linux and Windows.

Relevant local commits include:

- `100f5dc` — native Chromium headless on macOS; avoid Xvfb
- `8f6bd40` — avoid launching Chrome solely for version detection; improve headless stability
- `7e80eb6` — macOS maintenance notes
- `7e9b3f6` — reusable LLM context and documentation
- `9b7f7f2` — Apple Silicon ChromeDriver selection and ad-hoc signing

## LaunchAgent configuration

The service runs as the logged-in user, not as root.

Important environment values include:

- `HEADLESS=true`
- `DISPLAY=`
- `PYTHONWARNINGS` to suppress known `resource_tracker` shutdown noise

The LaunchAgent starts:

```text
/Users/john/GitHub/FlareSolverr/.venv/bin/python
/Users/john/GitHub/FlareSolverr/src/flaresolverr.py
```

## Service commands

Check whether the service is loaded:

```bash
launchctl print gui/$(id -u)/org.flaresolverr
```

Restart the service:

```bash
launchctl kickstart -k gui/$(id -u)/org.flaresolverr
```

Inspect the running process:

```bash
ps axww -o pid,ppid,user,start,command | grep -i '[f]laresolverr'
```

## Functional verification

Use this test after any update or service change. It prints only the important fields and does not dump the returned HTML:

```bash
curl -sS -X POST http://127.0.0.1:8191/v1 \
  -H 'Content-Type: application/json' \
  --data '{"cmd":"request.get","url":"https://www.google.com/","maxTimeout":60000}' \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print("status:", d.get("status")); print("version:", d.get("version")); print("url:", d.get("solution",{}).get("url"))'
```

Expected result:

```text
status: ok
```

A successful result confirms that FlareSolverr can launch Chrome and complete a browser request using the native-headless path.

## Chrome updates while FlareSolverr is running

On December 15, 2026, Chrome had updated to 159 while the running service and
both cached ChromeDriver binaries still reported 158. Restarting the service
loaded driver 159 and both Jackett tests passed. This observation predates the guard.

On macOS, each new browser launch in `src/utils.py` reads the app bundle version.
When the major version changes, the service drops the in-memory driver path and
user agent before creating browser options. The existing driver manager then
selects a driver for the new major version. The first verified session refreshes
the user-agent cache. Same-major patch updates keep the cached driver.

A process-local lock serializes browser startup, including downloads. Requests
using an already open browser continue independently. Existing sessions retain
their original browser until closed. The status endpoint can still show the old
version until the next browser launch. No additional scheduler or package is needed.

### Checking an update

Inspect the existing log for version changes, verified sessions and failures.

```zsh
grep -E 'Chrome major changed|Verified Chrome [0-9]+ and ChromeDriver|Chrome startup verification failed' ~/Library/Logs/FlareSolverr/FlareSolverr.log | tail -20
```

The check compares the major versions reported by Selenium for the browser and
driver with the installed major when available. If the bundle cannot be read,
the service checks the session versions against each other and reads the bundle
again on the next launch. Missing session versions or a mismatch cause the new
session to close. A failed launch clears the in-memory driver path for a retry
on the next request. Repeated failures warrant checking driver availability
and startup errors. The guard does not restart the LaunchAgent or clear cookies.

### Offline regression tests

Run from the repository root using the existing Python 3.14 virtual environment.
The tests use simulated browser sessions and a temporary cache.

```zsh
.venv/bin/python -m unittest discover -s src -p 'test_macos_versions.py' -v
```

Before merging, also perform the live service check above and verify the log
shows matching versions. If needed, restore the previous branch and restart
the service using the rollback procedure below.

## Safe update procedure

Do not reset this branch to upstream or update it in place without preserving the local commits.

Commit any pending macOS or Apple Silicon fixes first. Confirm the working tree is clean and fetch upstream:

```bash
cd /Users/john/GitHub/FlareSolverr
git status --short --branch
git fetch upstream
```

Create a temporary update branch from the known-working branch:

```bash
git switch john/macos-headless-fixes
git switch -c john/macos-headless-update-YYYYMMDD
```

Merge current upstream:

```bash
git merge upstream/master
```

Conflicts are most likely in `src/utils.py`. Preserve the macOS native-headless behavior while incorporating upstream changes.

If Python requirements changed, update the existing virtual environment from the project’s current dependency files rather than recreating it blindly.

Then restart the LaunchAgent and run the functional verification test above.

Only after the service and browser test succeed should the updated branch be merged into `john/macos-headless-fixes` and pushed to the fork. A normal push preserves the existing published history.

## Rollback

Before updating, record the current commit:

```bash
git rev-parse HEAD
```

If an update fails, return to the known-working branch:

```bash
git switch john/macos-headless-fixes
launchctl kickstart -k gui/$(id -u)/org.flaresolverr
```

## Documentation location

Keep this information in `MACOS_NOTES.md` rather than replacing upstream’s main `README.md`. This minimizes documentation conflicts during future upstream updates.

The machine-readable companion file is:

```text
LLM_CONTEXT_flaresolverr_macos_headless.json
```
