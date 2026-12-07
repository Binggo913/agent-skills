---
name: termius-vault
description: >-
  Migrate SSH hosts and linked keys bidirectionally between Termius Desktop and
  OpenSSH `.ssh` directories, export vault data as JSON, and audit host-to-key
  bindings. Live vault access controls Windows Termius from WSL; saved JSON
  exports also work offline. Does not test live SSH logins.
license: MIT
compatibility: >-
  Live vault access requires Windows Termius Desktop, WSL interop (`cmd.exe`
  and `wslpath`), and Python 3.8+ (uses Termius's bundled runtime; no separate
  Windows Node install needed). Generating `.ssh` files from a saved JSON
  export runs on Python alone. macOS live vault access is unverified and
  requires machine-specific assessment.
disable-model-invocation: true
metadata:
  platform: windows
  category: ssh
---

# Termius Vault

Migrate and inspect the current user's SSH hosts and linked keys between Termius Desktop and OpenSSH `.ssh` directories. Run helper commands from this skill directory: `stdout` emits structured JSON, while progress and diagnostics go to `stderr`. Read only the reference file needed for the current task.

## Operations

| Task | Command | On-Demand Reference |
|---|---|---|
| Import (`OpenSSH → Termius`) | `scripts/termius.sh import <source>...` | [Source merging, filters & parser limits](references/import.md) |
| Export to OpenSSH (`Termius → OpenSSH`) | `scripts/termius.sh export-ssh <target-.ssh-dir>` | [Target `.ssh` files, `--keys`, `--from` JSON & macOS](references/export-ssh.md) |
| Export JSON or audit bindings | `scripts/termius.sh export` / `verify` / `doctor` | [Command flags, app lifecycle & recovery](references/commands.md) |
| Declarative additions or multi-step runs | `scripts/termius.sh push <spec>` / `batch <plan>` | [Push specs & batch execution](references/commands.md) |
| Schema or app-upgrade diagnosis | Inspect controller / vault schema | [Reverse-engineered vault format](references/termius-format.md) |

## Quick CLI Examples

Run from `termius-vault/`. Each command below is an independent task, not a multi-step sequence:

```bash
# Import OpenSSH hosts and referenced keys into Termius
scripts/termius.sh import "$HOME/.ssh"

# Export Termius hosts to WSL OpenSSH config (metadata only by default)
scripts/termius.sh export-ssh "$HOME/.ssh"

# Export Termius hosts + authorized private keys to Windows OpenSSH config
scripts/termius.sh export-ssh "/mnt/c/Users/<WindowsUser>/.ssh" \
  --platform windows --keys
```

YAML specs additionally require `PyYAML`. Windows targets apply Windows ACLs; Linux/WSL targets apply POSIX `700`/`600` permissions. Both directions are **add-only**: existing aliases, labels, and key files are preserved rather than overwritten.

## Safety & Operational Boundaries

- **Platform & target paths**: Live vault access bridges WSL to Windows Termius Desktop, while `export-ssh --from <export.json>` runs without Termius. Always confirm the intended target `.ssh` directory—WSL's `~/.ssh` is separate from `/mnt/c/Users/<WindowsUser>/.ssh`. **macOS support is theoretical and unverified**; assess the actual machine via [export-ssh.md](references/export-ssh.md#macos-support-assessment) rather than assuming Windows tooling applies.
- **App restarts & CDP exposure**: Never pass `--restart` without explicit user permission, because restarting Termius closes active SSH terminals. By default, read commands reuse an existing CDP session or restore Termius's initial state afterward. Pass `--keep-debug` only on explicit request—leaving CDP open exposes local vault access.
- **Add-only writes & backups**: Writing to Termius requires a stopped-database backup first and only inserts missing labels (same-named keys are not compared by fingerprint or replaced). Exporting to OpenSSH writes generated hosts to an included `config.termius` file, backs up modified configs, and never overwrites existing aliases or key contents. Never silently overwrite conflicts or delete backups.
- **Credential authorization**: Writing private key files during `export-ssh` requires `--keys`, and passwords or key passphrases are never written to OpenSSH configs. Raw `export --keys` (private keys) and `export --secrets` (passwords and passphrases) require explicit user authorization—never echo or commit exported secrets. Note that Termius itself may sync imported records to Termius Cloud if the user is signed in.

## Keep Workflows Minimal

- Pass multiple OpenSSH directories or config files to a single `import` invocation; use `batch` when combining multiple vault operations in one Termius lifecycle.
- Run `doctor` or `--dry-run` only when diagnosing setup or previewing diffs, not as mandatory boilerplate before every command.
- `push` and `import` already return locally `verified` mappings—do not launch a redundant `verify` pass without reason. Local verification confirms database or file writes only, not cloud sync, UI display, or live SSH login.
