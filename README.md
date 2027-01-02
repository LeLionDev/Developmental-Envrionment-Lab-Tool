# Poor Man's Lab Checkout Tool

![Tool screenshot](assets/GUI_demo.png)

A lab checkout/reservation tool built around a "poor man's message queue": instead of real
client-server networking (which is restricted in this environment), the server and clients
communicate entirely through a shared filesystem directory.

## How it works

- A **server** (`poor_man_server.py`) owns a local SQLite database tracking which labs are
  occupied by whom. It polls a shared directory for request files dropped in by clients,
  applies them to the database, and writes out a snapshot (`status.json`) for clients to read.
- A **client** (`poor_man_lab_tool.py`, a small always-on-top tkinter window) reads that
  snapshot to show live lab status, and lets you check out or release a lab by writing a
  request file into the same shared directory.
- The database itself never lives in the shared directory and is never written by more than
  one process -- only the server touches it. This avoids the file corruption you'd risk from
  multiple machines writing to the same SQLite file over a network share.

```
client  --writes req_*.json-->  shared dir  --polled by-->  server  --writes-->  local .db
client  <--reads status.json--  shared dir  <--exports----  server
```

## Requirements

Everything here is Python standard library only -- no `pip install` needed to run the server
or the client from source. Developed and built against Python 3.14 (the version CI uses).

The client identifies you by your full name from Active Directory, so client machines must be
domain-joined Windows machines (see [User identity](#user-identity)).

## Setup

### 1. Pick a shared directory

Choose a directory both the server machine and all client machines can read/write -- typically
a network share. This is your **queue root**.

### 2. Create `init.json`

A one-time setup file listing the labs to track. It lives wherever you want (commonly right in
the queue root), and only needs to exist before the server's first run:

```json
{
    "labs": ["labA", "labB", "labC", "labD", "labE", "labF"]
}
```

Re-running the server against an updated `init.json` (e.g. to add a lab) is safe -- seeding is
idempotent. With `poor_man_persistent_db: true`, existing labs keep their occupant and
maintenance state. With `false`, occupants are cleared on startup (see step 3).

### 3. Create `poor_man.json`

Copy `poor_man.json` (checked into this repo as a template) and fill in real, absolute paths
for your environment:

```json
{
    "poor_man_message_queue_root": "/path/to/your/shared/dir",
    "poor_man_message_init_config": "/path/to/your/shared/dir/init.json",
    "poor_man_db_path": "/path/to/a/local/dir/poor_man.db",
    "poor_man_window_corner": "bottom_right",
    "poor_man_persistent_db": false
}
```

- `poor_man_message_queue_root` -- the shared directory from step 1.
- `poor_man_message_init_config` -- path to the `init.json` from step 2.
- `poor_man_db_path` -- **must be on local disk on the server machine**, not inside the shared
  directory. This is the one setting that matters most for correctness.
- `poor_man_window_corner` -- client-only; which screen corner the window snaps to
  (`top_left`, `top_right`, `bottom_left`, or `bottom_right`). Optional -- defaults to
  `bottom_right` if omitted, and the client rewrites this automatically whenever you use the
  Reset corner picker.
- `poor_man_persistent_db` -- server-only. `true` keeps all lab state across server restarts.
  `false` starts each run fresh: every occupant is cleared and labs no longer listed in
  `init.json` are dropped, but maintenance flags are kept.

Keep a real, filled-in copy of this file out of version control (it's environment-specific) --
only the placeholder template belongs in the repo.

### 4. Run the server

```
python3 poor_man_server.py /path/to/your/poor_man.json
```

This runs forever: seeds the database from `init.json` on startup, then polls the queue
directory every few seconds, processing any pending requests and refreshing `status.json`.
Leave it running on one machine (it doesn't need to be a client machine).

### 5. Run the client

```
python3 poor_man_lab_tool.py /path/to/your/poor_man.json
```

Or, if a packaged `.exe` build is available (see below), just double-click it -- it looks for a
`poor_man.json` sitting next to it automatically, no argument needed.

The title bar shows the version (`Lab Tools v0.1.12`, or `Lab Tools dev` when run from source
or built locally). Until labs appear, the window shows one of two startup messages:

- **Waiting for server...** -- `status.json` isn't in the queue root yet. Either the shared
  directory isn't reachable from this machine, or the server hasn't run yet.
- **Gathering user details...** -- the client is still looking up your full name. Labs (and
  their buttons) only appear once it has one, so every request carries your real name. The
  lookup retries every few seconds until it succeeds.

Once both are resolved, a small always-on-top window appears showing each lab: green means free, red means occupied
(with the occupant's name shown underneath). Click a free lab's button to check it out; once
you hold it, the same button becomes "Release".

Right-click any lab to open its menu:

- **Kick \<name\>** -- force-releases a lab someone else holds, after a confirmation. Disabled
  for free labs and labs you hold.
- **Mark under maintenance / Clear maintenance** -- flags a lab as possibly not fully
  functional. A flagged lab shows yellow/black hazard stripes in place of its name. It can
  still be checked out, but the client asks you to confirm first.

The toolbar above the labs has three buttons:

- **Reset** -- opens a small picker to snap the window to whichever screen corner you want
  (top-left, top-right, bottom-left, bottom-right). The chosen corner is remembered in
  `poor_man.json` and restored on the next launch.
- **Kill All RDP** -- force-closes all `mstsc.exe` (Remote Desktop) processes on the client
  machine. Windows only.
- **Stay on Top** -- toggles whether the window keeps reasserting itself above other windows.

## User identity

The name shown on a lab you check out (and recorded in the server log) is your full name,
looked up by `get_user.py`:

- **Windows** -- your Active Directory display name, via the .NET
  `System.DirectoryServices.AccountManagement` class run through PowerShell. This doesn't
  need the RSAT / `Get-ADUser` module and works without admin rights. Directory names in
  `Last, First Middle` form are shown as `First Last`.
- **Linux** -- the full-name field from `getent passwd`. Only useful for running the client
  from source.

If the lookup fails, for example on a machine that isn't domain-joined, the client stays on
"Gathering user details..." and keeps retrying instead of continuing without a name.

## Running the tests

```
python3 -m unittest discover -s tests -v
```

## Packaging the client as a standalone `.exe`

The client (not the server) can be packaged into a single-file Windows executable that needs
no Python installation to run, using [PyInstaller](https://pyinstaller.org/):

```
pip install pyinstaller
pyinstaller PoorManLabTool.spec
```

The build settings (single file, no console window) live in `PoorManLabTool.spec`, the same
file CI uses. This has to be built on a Windows machine (PyInstaller doesn't cross-compile).
The output, `dist/PoorManLabTool.exe`, is fully self-contained -- distribute it alongside a
filled-in `poor_man.json` in the same folder, and nothing else needs to be installed on the
machines that run it. Building and running it both work without admin rights.

A local build always shows version `dev`. Real version numbers come from CI.

### Builds and releases (GitHub Actions)

The **Build executables** workflow (`.github/workflows/build-executables.yml`) builds the
executables in three ways:

- **Pull request** -- every PR (and every push to one) builds automatically. Download the
  `.exe` from the run's artifacts to test the change before merging.
- **Manual run, any branch** -- builds the `.exe` and attaches it to the workflow run as a
  downloadable artifact, for testing a branch before merging:
  ```
  gh workflow run build-executables.yml --ref <branch>
  gh run download --name PoorManLabTool-windows
  ```
- **Pushing a `vX.Y.Z` tag** -- stamps the tag into `_version.py` (which is `"dev"` in the
  repo), builds, and creates a **draft** GitHub release with the executables attached. Review
  the draft and publish it by hand.

## Notes and known limitations

- Checkout is first-come-first-served. A lab is released by whoever holds it, or by anyone
  through Kick. There are no permission checks, since every user is a trusted dev.
- "Kill All RDP" and window corner-snapping are Windows-tested; the corner picker also works
  on Linux, but window-manager behavior can vary (Wayland compositors especially).
- There's no client-driven setup flow; `init.json` is a static file the server reads at
  startup, not something sent from the GUI.
- The client lays labs out in a single row that grows with the lab count, with no wrapping or
  scrolling -- keep `init.json` to roughly **6-8 labs** for now. Beyond that the window can
  grow wider than the screen and push labs off the edge with no way to reach them.
