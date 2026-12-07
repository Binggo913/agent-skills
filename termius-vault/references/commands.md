# Commands, App Lifecycle, and Recovery

Covers CLI subcommands, declarative `push` and `batch` specs, Termius process/CDP lifecycle, database backups, and troubleshooting. For OpenSSH source parsing see [import.md](import.md); for `.ssh` file generation see [export-ssh.md](export-ssh.md).

## Subcommand Reference

| Command | Output | Vault Writes |
|---|---|---|
| `doctor` | Checks WSL interop, Termius paths, crypto module, credential presence, and running processes (no GUI launch) | None |
| `export` | JSON of hosts and `known_hosts`; `--keys` includes linked keys, `--secrets` also includes passwords/passphrases | None |
| `export-ssh <target>` | Writes OpenSSH config (`--keys` authorizes writing private key files) | Target `.ssh` only |
| `verify` | Host/address/port/user/auth summary; never prints secret values | None |
| `push <spec>` | Inserts missing keys and hosts, returns verified mappings and backup path | Add-only |
| `import <source>...` | Parses and merges OpenSSH sources, then executes the same add-only write flow as `push` | Add-only |
| `push/import --dry-run` | Compares spec against live vault and reports existing/missing labels without modifying records | None |
| `batch <plan>` | Executes multiple `export`, `verify`, or `push` steps in order within a single Termius lifecycle | Per step |

### Key Flags & Environment Variables

- **`--restart`**: Permits closing a running Termius Desktop instance (and any active SSH terminals inside it) when CDP attachment or a pre-write backup requires stopping the app. Not needed when Termius is already closed, or when reading from an instance that already has CDP enabled.
- **`--keep-debug`**: Leaves the managed CDP debugging instance running after the command finishes instead of shutting down or restarting normally. Explicit opt-in only—any local process can reach the vault while CDP remains open.
- **`--keys` / `--secrets`**: On `export`, includes host-linked keys (`--keys`) or keys plus passwords/passphrases (`--secrets`); unreferenced standalone keys are not exported. On `export-ssh`, `--keys` authorizes writing private key files. JSON specs work with the Python standard library; YAML specs require `PyYAML`.
- **Environment**: `TERMIUS_EXE` overrides the Windows `Termius.exe` path; `TERMIUS_CDP_PORT` overrides the loopback debugging port (default `9222`).

## Push Spec

```json
{
  "keys": {
    "work": { "private_key_file": "~/.ssh/id_ed25519_work" }
  },
  "hosts": [
    {
      "label": "build",
      "address": "192.0.2.10",
      "port": 2201,
      "user": "alice",
      "key": "work"
    }
  ]
}
```

- Each host specifies either `"key"` or `"password"`; `"port"` defaults to `22`.
- `"private_key_file"` expands on the WSL side and automatically loads a matching `.pub` sibling if present; alternatively provide `"private_key"`, `"public_key"`, and `"passphrase"` inline. Prefer absolute or `~` paths.
- Hosts and keys match existing vault entries **by label only**—existing keys with the same label are reused without comparing key material. Only keys referenced by newly inserted hosts are added, and duplicate host labels within one spec are rejected.
- Templates: [desired.example.json](examples/desired.example.json) and [desired.example.yaml](examples/desired.example.yaml). Never place real credentials in tracked example files.

## Batch Execution

Use `batch` when performing multiple vault operations (for example, pushing new hosts and exporting an updated inventory) so Termius starts, backs up, and refreshes at most once:

```json
{
  "operations": [
    { "command": "push", "desired": "desired.local.json" },
    { "command": "export" }
  ]
}
```

- Run `scripts/termius.sh batch "<plan.json>"` (pass `--restart` only with user permission). Single `import` or `push` tasks do not need `batch`, and multi-directory OpenSSH imports should pass multiple sources to `import` directly.
- Supported batch steps: `export` (`"keys": true`, `"secrets": true`), `verify`, and `push` (`"dryRun": true`, inline `"desired"` object or path relative to the plan file).
- One batch reads `Termius/localKey` once, shares one CDP session, takes at most one pre-write IndexedDB backup, and performs a single normal restart at the end to trigger UI refresh and cloud sync.

## Application Lifecycle and GUI Behavior

Note: `export-ssh` is a **read** of Termius (unless `--from <json>` is used, which never touches Termius).

| Initial Termius State | Vault Reads (`export`, `verify`, `export-ssh`, `--dry-run`) | Vault Writes (`push`, `import`, write `batch`) |
|---|---|---|
| **Closed** | Launch CDP once → read → close (stays closed) | Back up IndexedDB → launch CDP once → write → restart normally |
| **Running (no CDP)** | Refuses without `--restart`; with `--restart`, runs one CDP cycle then restarts normally | Requires `--restart`; stops app, backs up IndexedDB once, writes via CDP, then restarts normally |
| **Running (usable CDP)** | Reuses open CDP connection without interrupting the app | No-op reuses CDP; actual writes require `--restart` to stop, back up, write, and restart normally |

- Helper subprocesses (`powershell`, `tasklist`, `taskkill`) run hidden, whereas `Termius.exe` itself is intentionally launched **without** `windowsHide` so Chromium does not lock its main window in an invisible state. Expect brief window activity rather than completely invisible headless execution; never patch Termius's installed files to hide windows.
- Vault writes span multiple IndexedDB databases and are **not transactional** across the entire record graph—if an interruption occurs mid-write, inspect mappings before retrying.

## Backups, Temporary Files, and Recovery

- **IndexedDB backups**: Saved before any Termius write to `%APPDATA%\Termius-backup-<timestamp>-<pid>\IndexedDB`. If stopping Termius or copying IndexedDB fails, the write aborts before touching the database. Keep backups private, as they contain encrypted credentials.
- **Temporary staging**: Prepared specs are staged inside a private per-run Windows temp directory and deleted on normal exit, error, or handled signal.
- **Manual rollback**: Automatic rollback is intentionally avoided so partial state can be inspected safely. To restore a local backup:
  1. Obtain user permission to close Termius and confirm all `Termius.exe` processes have exited.
  2. Back up the current failed `%APPDATA%\Termius\IndexedDB` directory as well.
  3. Replace `%APPDATA%\Termius\IndexedDB` with the chosen backup's `IndexedDB` copy, launch Termius normally, and run `verify`. (Restoring local files does not roll back changes already synced to Termius Cloud.)

## Troubleshooting

- **Missing local key (`Termius/localKey`)**: Sign in to Termius Desktop under the target Windows user account and run `scripts/termius.sh doctor`. Never print the raw key value.
- **Termius is already running without CDP**: Ask permission before passing `--restart`, and batch multiple operations to avoid repeated restarts.
- **CDP port busy or target not ready**: Never attach to an unrelated Chromium/Electron browser. Wait for startup or set an unused `TERMIUS_CDP_PORT`.
- **Termius process is running, has no visible window, and clicking the desktop shortcut does nothing**: Termius was previously launched with `windowsHide` / `SW_HIDE`, causing the hidden process to hold the single-instance lock. Calling `ShowWindow(hwnd, SW_SHOWNORMAL)` on its window handle restores visibility without touching vault data; otherwise terminate the hidden process and launch Termius normally.
- **Stale `.termius-vault-lock` in `%APPDATA%\Termius`**: Verify no `termius-ctl` process is active before removing an empty lock directory; never delete a live lock to force concurrent access.
- **Schema errors after a Termius update**: Consult [termius-format.md](termius-format.md)—vault internals are reverse-engineered and may change across releases.
