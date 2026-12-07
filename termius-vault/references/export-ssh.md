# Export to OpenSSH: Termius → `.ssh`

Covers generating OpenSSH `.ssh` files from Termius (`export-ssh`), private-key output permissions, offline conversion from saved JSON (`--from`), and macOS assessment. For shared Termius read flags and app lifecycle rules, see [commands.md](commands.md#application-lifecycle-and-gui-behavior).

## Select the Target `.ssh` Directory

Run commands from `termius-vault/`. Always pass an explicit destination path so WSL `~/.ssh` and Windows `/mnt/c/Users/<WindowsUser>/.ssh` are never confused:

```bash
# Export connection metadata to WSL OpenSSH config (no private keys written)
scripts/termius.sh export-ssh "$HOME/.ssh"

# Export connection metadata + authorized private keys to Windows OpenSSH config
scripts/termius.sh export-ssh "/mnt/c/Users/<WindowsUser>/.ssh" --platform windows --keys
```

- **Metadata by default**: Without `--keys`, only host connection settings are written, and key-backed hosts report that `IdentityFile` still needs configuration.
- **Authorized key export (`--keys`)**: Explicitly authorizes writing host-linked private keys to disk. Login passwords and key passphrases are never written to OpenSSH files; encrypted private keys remain encrypted.
- **Filtering & dry runs**: `--only` and `--exclude` accept repeatable or comma-separated host-label globs. `--dry-run` previews `added` and `skipped` hosts without creating directories or modifying files.
- **Single streaming read**: Reading from live Termius streams vault JSON directly into the writer without creating an intermediate plaintext dump on disk, and treats Termius strictly as a read source.

## Generated File Layout & Safety Rules

- **Non-destructive `Include`**: Existing `config` blocks stay intact. The writer prepends a single quoted absolute `Include` pointing to `config.termius` and writes generated host blocks there so trailing `Host *` defaults in `config` continue to work. Hosts whose aliases already exist in `config` are skipped.
- **Alias sanitization**: Termius labels are sanitized into valid SSH aliases; duplicate sanitized names within the same export receive numeric suffixes.
- **Content-addressed key files**: Authorized keys are written to `termius_keys/key_<content-hash>`. Re-running reuses identical key files and refuses to overwrite a file whose contents differ. Only keys linked to newly added, non-excluded hosts are written.
- **Idempotent backups**: Before modifying an existing SSH config file, the writer saves a private `*.backup-*` copy. No-op runs create neither duplicate entries nor extra backup files. Subsequent changes in Termius do not overwrite existing OpenSSH entries.
- **Filesystem permissions**:
  - *POSIX (`linux` / WSL)*: Directories use `0700`; config, key, and backup files use `0600`.
  - *Windows (`--platform windows`)*: Empty staged files are locked down to the current Windows user's ACL via a hidden PowerShell helper **before** secret material is written (WSL `chmod` alone does not enforce Windows NTFS ACLs).
- **Concurrency & symlink guards**: A `.termius-vault-export.lock` file prevents concurrent writers (remove a stale lock only after verifying no export is active). Symlinked target directories are rejected; pass the real target path instead.

**Scope of exported fields**: Migrates address, port, username, and a single host-linked private key. Passwords, `known_hosts`, host groups, proxy/jump rules, certificates, and PPK keys requiring format conversion are not migrated.

## Offline Export from Saved JSON (`--from`)

```bash
# 1. Export vault JSON with linked keys (requires user authorization; omits passwords/passphrases)
scripts/termius.sh export --keys > /path/to/private-export.json

# 2. Convert saved JSON into OpenSSH config without starting Termius or WSL interop
scripts/termius.sh export-ssh "<target-.ssh-dir>" --from "/path/to/private-export.json" --keys
# Equivalent pure-Python command:
python3 scripts/vault_to_ssh.py "<target-.ssh-dir>" --from "/path/to/private-export.json" --keys
```

- For metadata-only config generation, an ordinary redacted `scripts/termius.sh export` JSON is sufficient.
- JSON produced by `export --secrets` is also accepted, though passwords and passphrases are always stripped from OpenSSH output.
- Never commit exported JSON to Git. Note that `Include` and `IdentityFile` paths written into `config.termius` are absolute paths for `<target-.ssh-dir>`.

## macOS Support Assessment

macOS uses a standard POSIX `~/.ssh` layout, so `vault_to_ssh.py --platform macos` is **theoretically compatible for writing `.ssh` files**, but **has not been verified on macOS hardware**:

- Confirm which machine holds the Termius vault and which machine's `~/.ssh` directory is the target. Passing `--platform macos` on WSL/Linux does not rewrite local paths into macOS home paths.
- If an authorized JSON export is already present on a Mac, `python3 scripts/vault_to_ssh.py "$HOME/.ssh" --from <export.json> --platform macos` can be evaluated after checking local Python, OpenSSH, and file permissions.
- **Live vault reading on macOS is not implemented**: the shipped controller relies on Windows Credential Manager, `%APPDATA%\Termius`, and `win-x64/termius.node`. Reading a native macOS Termius installation would require macOS Keychain integration and `~/Library/Application Support/Termius` paths—do not assume the Windows bridge works on macOS.
