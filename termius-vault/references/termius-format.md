# Termius Local Vault Format (Reverse-Engineered Notes)

Reference notes from inspecting Termius Desktop on Windows. Internal store names and record schemas may change across Termius releases—treat this document as a diagnostic map rather than a stable public API, and re-verify after app upgrades.

Read this file only when diagnosing controller or schema issues. For CLI usage, lifecycle rules, and recovery, see [commands.md](commands.md).

## Windows Storage Layout

| Location | Contents |
|---|---|
| `%APPDATA%\Termius\IndexedDB\file__0.indexeddb.leveldb` | Dexie / IndexedDB vault databases (`hosts`, `keys`, `known_hosts`, etc.) |
| `%APPDATA%\Termius\Local Storage\leveldb` | App settings and current user/team metadata |
| `%APPDATA%\Termius\session-logs-v2\*.log` | Encrypted terminal session logs |
| `%APPDATA%\Termius\Local State` | Electron DPAPI-wrapped `os_crypt` key (not used for vault records) |
| Windows Credential Manager → `Termius/localKey` | Base64-encoded 32-byte **local vault encryption key** |
| `%LOCALAPPDATA%\Programs\Termius\resources\app.asar.unpacked\node_modules\@termius\libtermius\win-x64\termius.node` | Bundled native libsodium crypto addon |

IndexedDB records live under the `file://` origin (`file__0`), allowing pages in the same `userData` context to access the databases directly.

## Local Encryption Key (`Termius/localKey`)

- Stored in Windows Credential Manager as a `CRED_TYPE_GENERIC` entry whose UTF-8 credential blob is a 44-character base64 string decoding to 32 bytes for `crypto.systems.FromEncryptionKey`.
- Termius reads this secret via `keytar` (`getPassword('Termius')`) and also caches `localKey` inside its `settings` IndexedDB store. The shipped controller reads Credential Manager exclusively.

## Native Crypto Module (`@termius/libtermius`)

```js
const native = require('.../@termius/libtermius/win-x64/termius.node');
const c = native.crypto;
c.init();
const sys = c.systems.FromEncryptionKey(Buffer.from(localKey_b64, 'base64'));
const plaintext = sys.decrypt(Buffer.from(ciphertext_b64, 'base64')).toString('utf8');
const ciphertext = sys.encrypt(Buffer.from('secret', 'utf8')).toString('base64');
```

- **Algorithms**: libsodium `xsalsa20poly1305` (symmetric) and `curve25519xsalsa20poly1305` (key pairs).
- **Ciphertext versions**: `c.versions` → `{ Unknown: 0, Version1: 1, ..., Default: 4 }`. Base64 strings starting with `B` indicate v4 (libsodium); `A` indicates legacy v3 (RNCryptor). `c.utils.getVersionFromCiphertext` expects a `Buffer`, not a string.
- **Runtime ABI**: Invoking `Termius.exe` with `ELECTRON_RUN_AS_NODE=1` loads `termius.node` with an exact ABI match—no external Windows Node.js installation is needed.

## Dexie / IndexedDB Databases

Each logical entity collection lives in its own IndexedDB database with a single object store (`keyPath: "local_id"`, `autoIncrement: true`, indexes `&local_id, &id, status`):

| Database / Store | Purpose |
|---|---|
| `hosts` | Host records (each points to an `ssh_configs` row) |
| `ssh_configs` | Connection settings (`port`, `identity` pointer, Mosh/env options) |
| `ssh_identities` | Auth credentials (`username`, `password`, or `ssh_key` pointer) |
| `keys` | SSH key pairs (`private_key`, `public_key`, `passphrase`) |
| `ssh_config_identities` | Join table linking `ssh_configs` ↔ `ssh_identities` |
| `known_hosts` | Pinned server host keys |
| `activities` | Connection activity history |
| `settings` | Cached `localKey`, `last_sync`, and account/team state |

## Record Shapes & Field Encryption

Syncable records share `id`, `local_id`, `updated_at`, `encrypted_with`, `is_shared`, `status`, and `changedFields`:

- Every field listed in the model's `cryptoFields` (plus `content`) is stored as base64 libsodium ciphertext.
- `content` stores an encrypted JSON string (`serializableFields: ["content"]`), whereas individual `cryptoFields` encrypt raw UTF-8 strings directly.

### `hosts`
- `cryptoFields`: `address`, `label`, `cloud_instance_id`, `cloud_instance_type`
- `plainFields`: `backspace`, `ip_version`, `os_name`
```jsonc
{
  "local_id": 0, "id": 0, "updated_at": "YYYY-MM-DDTHH:MM:SS",
  "ssh_config": { "id": 0, "local_id": 0 }, "group": null, "telnet_config": null,
  "encrypted_with": null, "is_shared": false, "credentials_mode": null,
  "address": "<ct>", "label": "<ct>", "backspace": "default",
  "ip_version": "AUTO", "os_name": "",
  "content": "<ct of JSON>", "status": "SYNCHRONIZED"
}
```
Decrypted `content`: `{"version":1,"address":"...","label":"...","backspace":"default","ip_version":"AUTO","os_name":"..."}`

### `ssh_configs`
```jsonc
{
  "port": 22, "identity": { "id": 0, "local_id": 0 },
  "proxycommand": null, "startup_snippet": null, "pam": null,
  "env_variables": "<ct>", "charset": null, "mosh_server_command": "<ct>",
  "use_mosh": false, "content": "<ct>", "status": "SYNCHRONIZED"
}
```
Decrypted `content`: `{"version":1,"env_variables":"{}","charset":null,"port":22,"mosh_server_command":"mosh-server new -s -l LANG=en_US.UTF-8","use_mosh":false}`

### `ssh_identities`
- `cryptoFields`: `label`, `password`, `username`
```jsonc
{
  "ssh_key": { "id": 0, "local_id": 0 }, "sshid_mode": null,
  "username": "<ct>", "password": "<ct>", "label": "<ct>",
  "is_visible": false, "content": "<ct>"
}
```
Decrypted `content`: `{"version":1,"label":"...","password":"...","username":"...","is_visible":false}`

### `keys`
- `cryptoFields`: `label`, `passphrase`, `private_key`, `public_key`
- Decrypted `content`: `{"passphrase":"...","private_key":"...","public_key":"...","label":"...","version":1}`

## CDP Execution & Cloud Sync Semantics

- Launching Termius with `--remote-debugging-address=127.0.0.1 --remote-debugging-port=<port>` exposes a `background-process` page target that has both `indexedDB` access (`file://` origin) and Node `require` integration, letting the controller read/write Dexie stores and call `termius.node` inside a single evaluated expression without third-party LevelDB parsers.
- Record `status` values include `SYNCHRONIZED`, `WRITING`, `UPLOADING`, `UPLOAD_COMPLETE`, `UPLOAD_FAILED`, `UPDATE_FAILED`, `CREATE_FAILED`, `DELETE_FAILED`, and `DELETED`.
- Locally inserted records start without a remote `id` in a pending-create state:
  1. Insert the linked record graph in order: `keys` → `ssh_identities` → `ssh_configs` → `hosts` → `ssh_config_identities`.
  2. Restart Termius normally (without debugging flags).
  3. Termius renders the new entries in the UI and assigns server `id`s on the next sync cycle (`SYNCHRONIZED`).
