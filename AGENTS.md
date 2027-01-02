# AGENTS.md

Guidance for any agent (or person) changing this codebase. It describes the system as designed:
its parts, who owns what, the contracts between them, and the rules that must hold. When code
and this document disagree, treat it as a bug in one of them and raise it; don't quietly
"fix" whichever side is more convenient.

## Purpose

A lightweight lab checkout tool for a small team of developers on Windows. Each dev runs a
small always-on-top client window showing every lab, who holds it, and whether it's under
maintenance. One server is the single source of truth for lab state.

## System model

```
 client (one per dev, Windows)                     server (one, Windows)
 ┌───────────────────────────┐   SSH: requests   ┌─────────────────────────────┐
 │ poor_man_lab_tool.py      │ ────────────────▶ │ poor_man_server.py          │
 │  - renders status         │                   │  - validates + applies      │
 │  - sends actions          │ ◀──────────────── │  - owns SQLite DB (local)   │
 │ get_user.py (identity)    │   SSH: status     │  - publishes status snapshot│
 └───────────────────────────┘                   └─────────────────────────────┘
```

| Component | Owns | Never does |
|---|---|---|
| Server (`poor_man_server.py`) | The SQLite database, the lab list, every state transition | Trust a client's view of state; let anything else write the DB |
| Client (`poor_man_lab_tool.py`) | Rendering, user interaction, its own window prefs | Change lab state locally; it only sends requests and renders the snapshot it gets back |
| Identity (`get_user.py`) | Resolving the current user's display name (AD via .NET on Windows) | Block the UI; the client waits for a name before enabling actions |
| Version (`_version.py`) | The version string shown in the title bar | Hold a hand-edited release number; CI stamps it from the git tag |

### Transport

Clients and the server talk over SSH. The transport carries the message contracts below
unchanged: swapping the transport must not change the request/status schemas, the action
semantics, or the DB. Keep transport code separate from state logic, so the server's
"apply an action" path can be tested without a network.

## Contracts

### Request (client → server)

```json
{"action": "<action>", "user": "<display name>", "lab": "<lab name>", "timestamp": "<ISO-8601>"}
```

### Actions

| Action | Effect | When it's a no-op |
|---|---|---|
| `checkout` | Sets the occupant to `user` if the lab is free. Allowed under maintenance. | Lab already occupied (first come, first served) |
| `release` | Clears the occupant if `user` holds it | `user` isn't the occupant |
| `force_release` | Clears the occupant regardless of who holds it ("kick") | Lab already free |
| `maintenance_on` / `maintenance_off` | Sets or clears the lab's maintenance flag. Never touches the occupant. | — |

- Requests for unknown labs and unsupported actions are rejected and logged, never applied.
- Every request is logged with who did what to which lab.
- The supported actions live in one place on the server (`SUPPORTED_ACTIONS`). Adding an
  action means: server handling + client UI + tests + this table.

### Status snapshot (server → client)

```json
{"<lab>": {"occupant": "<display name>" | null, "maintenance": true | false}}
```

The snapshot is the whole truth: a client renders exactly what it receives and keeps no
state of its own about labs.

## State and persistence

- The DB lives on the server's local disk. It's never shared, networked, or opened by a client.
- Schema: `labs(name PRIMARY KEY, occupant, checked_out_at, maintenance)`. Schema changes ship
  with an in-place migration in `setup_db()` (an existing DB must keep working) and a test for it.
- The lab list comes from the server-side `init.json`. Seeding is idempotent.
- `poor_man_persistent_db`:
  - `true`: restart keeps everything.
  - `false`: restart is a "fresh day". It clears occupants and drops labs no longer in
    `init.json`, but **keeps maintenance flags**, because maintenance can mean a lab is
    actually broken.

## Configuration

Each machine has its own `poor_man.json` next to the executable/script. Machine-specific
values (paths, hostnames, which differ between client and server) stay per-machine and are
never centralized. Shared, non-machine data (the lab list) is owned by the server.
Client-only preferences (`poor_man_window_corner`) may be rewritten by the client itself.
Only placeholder templates are committed; real configs aren't.

## Invariants

These must always hold. A change that breaks one is wrong even if its tests pass.

1. Only the server writes lab state.
2. Maintenance never blocks checkout on the server. The client warns and asks for confirmation; the server just records it.
3. A restart never clears maintenance flags.
4. A client can't release a lab it doesn't hold except through `force_release`.
5. Confirmation dialogs, the right-click menu and the corner picker always appear above the client window and
   are never covered by the stay-on-top re-raise.
6. The client never shows actions before it knows who the user is.
7. The client stays responsive. Network, identity and file work run off the Tk main thread.

## Trust model

Every user is a developer with admin rights. Kick and the maintenance toggles are open to
everyone, and the `user` field in a request is trusted. Accountability comes from the server log,
not from permission checks. Don't add authorization layers unless asked.

## Platform

Windows only. The client is distributed as a single-file PyInstaller `.exe` built in CI.
Don't spend effort on macOS/Linux behavior. Windows-specific code (RDP kill, AD lookup,
window z-order) is fine without cross-platform fallbacks beyond not crashing.

## Client UI rules

- One column per lab: name, occupant, action button. Green = free, red = occupied.
- A lab under maintenance shows yellow/black hazard stripes in place of the name, whether it's free or occupied.
- A lab is never narrower than its maintenance label needs. Longer names widen it and are shown in full.
- Right-click on any part of a lab opens its menu: Kick (disabled for free labs and
  your own) and Mark / Clear maintenance.
- Destructive or risky actions (kick, checking out a lab under maintenance) ask for confirmation.
- Labs lay out in one row; the design targets roughly 6–8 labs.

## Changing the code

- **Enhance, don't replace.** Keep existing features and behavior unless the change is
  explicitly meant to remove them.
- **Contracts change on both sides together:** server, client, tests, and the tables in this file.
- **Server logic is tested.** Every action, its no-op case, and persistence/migration
  behavior has a unit test in `tests/`. New behavior comes with tests; bug fixes come with a
  test that failed before the fix.
- **Tests isolate state.** Each test gets a fresh temp DB and queue dir. A test that needs
  different settings (e.g. `persistent_db = True`) sets them itself and doesn't change the shared `setUp`.
- **Keep dependencies minimal:** the standard library plus the SSH library. Any other new
  dependency needs a stated reason.
- **Keep comments short.** Explain why, not what.

## Definition of done

- `python -m unittest discover -s tests` passes.
- README matches the actual behavior and config keys.
- This file still matches the design, or is updated in the same change.
- No debug prints, stray files, or stub tests without assertions.

## Versioning, builds, and releases

- Versions are git tags `vMAJOR.MINOR.PATCH`. `_version.py` holds `"dev"` in the repo, and CI
  stamps the tag into it at build time.
- Work happens on a branch and lands on `master` through a pull request.
- The **Build executables** workflow builds the Windows `.exe` as a downloadable artifact for
  any branch (manual run), so a change can be tested on a real machine before merge. Pushing
  a `v*` tag builds and creates a draft GitHub release with the executables attached.

## Git conventions

- Commits and PRs are authored by the repo owner's git identity only. No AI co-author
  trailers, "generated with" footers, or tool-specific tags or comments anywhere in code,
  commits, or PRs.
- Commit messages: short, plain description of what changed and why.
