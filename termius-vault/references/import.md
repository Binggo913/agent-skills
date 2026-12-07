# Import: OpenSSH → Termius

Covers OpenSSH config parsing, multi-source merging, host filtering, and importer boundaries. For shared CLI flags, Termius lifecycle rules, and backups, see [commands.md](commands.md).

Run commands from the `termius-vault` skill directory. Live vault writes bridge WSL to Windows Termius Desktop, while source-only config parsing runs on Python alone. For unverified macOS environments, see [export-ssh.md](export-ssh.md#macos-support-assessment).

## Merge Multiple Sources in One Pass

```bash
# Merge WSL and Windows OpenSSH configs in a single import lifecycle.
# Replace <WindowsUser>; add --restart only with permission to close active sessions.
scripts/termius.sh import "$HOME/.ssh" "/mnt/c/Users/<WindowsUser>/.ssh"
```

- Passing multiple `.ssh` directories or config files prepares a single merged spec and runs one Termius lifecycle.
- **Conflict resolution**: If the same host alias appears in multiple sources, the first source wins.
- **Key deduplication**: Referenced keys are deduplicated by resolved file path; distinct key files that share a filename receive distinct Termius key labels.
- **Add-only**: Existing Termius host and key labels are skipped rather than overwritten.
- **Built-in verification**: Output includes verified local host mappings. Add `--dry-run` only when you want to preview additions against the live vault without writing records.

## Preview Parsed Hosts Offline (Without Launching Termius)

```bash
python3 scripts/sshconfig_to_spec.py "$HOME/.ssh" --only 'build-*'
```

Prints extracted host labels, addresses, users, ports, and key-file paths (without embedding private key material). Because it does not open Termius, it does not check which labels already exist in the vault. Use this for inspecting complex SSH configs, not as a required step before `import`.

## Host Filters and Path Resolution

```bash
scripts/termius.sh import "$HOME/.ssh" --only 'build-*' --only 'deploy-*'
scripts/termius.sh import "$HOME/.ssh" --only 'prod-*' --exclude 'prod-legacy'
scripts/termius.sh import "/mnt/c/Users/<WindowsUser>/.ssh" --only 'build-*,deploy-*'
```

- `--only` and `--exclude` accept repeatable or comma-separated glob patterns; `--exclude` takes precedence.
- Only hosts retained after filtering have their `IdentityFile` keys read and imported; keys referenced solely by excluded hosts are ignored.
- If any retained host points to a missing key file, preparation aborts before touching Termius.
- Pass WSL-accessible `.ssh` directories or config files. Windows drive paths (`C:/...`, `D:\...`) in `IdentityFile` and `Include` directives are mapped automatically to `/mnt/<drive>/...`, and `~` resolves against the source config's inferred home directory.

## Parser Scope & Limitations

`sshconfig_to_spec.py` is a focused static parser, not `ssh -G`:

- **Supported**: Concrete `Host` aliases, `HostName`, `User`, `Port`, the first `IdentityFile`, simple `Host` wildcard inheritance, first-value-wins scalar options, and basic quoted/absolute or source-relative `Include` directives.
- **Not migrated**: Wildcard-only host blocks (cannot enumerate concrete aliases), multiple `IdentityFile` entries per host, `Match` / `exec` blocks, `ProxyJump` / `ProxyCommand`, SSH agent forwarding, `%h`/`%r` token expansion, SSH certificates, and full OpenSSH conditional `Include` semantics.
- For complex configs, preview with `sshconfig_to_spec.py` or write an explicit `push` spec ([commands.md](commands.md#push-spec)). Local database insertion does not validate end-to-end SSH connectivity.
- If a straightforward single-file migration is already covered by Termius's built-in SSH config importer UI, prefer the native UI; use this skill for scripted filtering, multi-source merges, or automated vault inspection.
