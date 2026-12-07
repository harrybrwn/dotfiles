# antigravity

Installs [Google Antigravity](https://antigravity.google) (Linux x64/arm64) from
the upstream tarball into `/opt` and wires it up system-wide.

| Path | Purpose |
| --- | --- |
| `/opt/Antigravity-x64/` | Unpacked application (binary: `antigravity`) |
| `/usr/local/bin/antigravity` | Symlink on `PATH` |
| `/usr/share/icons/hicolor/512x512/apps/antigravity.png` | Icon, extracted from `resources/app.asar` |
| `/usr/share/applications/Antigravity.desktop` | Application menu entry |

The role escalates with `become` itself, so run it without `become: true` in the
play.

## Upstream layout

```
https://storage.googleapis.com/antigravity-public/antigravity-hub/<version>/<platform>/Antigravity.tar.gz
```

`<version>` is a full release id such as `2.38.0-4725664708952064` and
`<platform>` is `linux-x64` or `linux-arm64`. The archive unpacks to the single
directory `Antigravity-x64/`.

## Updating

A stamp file (`/opt/Antigravity-x64/.antigravity-stamp`) records the installed
version and checksum. Bump `antigravity_version` (and `antigravity_checksum`),
then re-run the role: the archive is downloaded into `/var/cache/antigravity/`,
unpacked into a staging directory inside `/opt`, and swapped into place only
when the stamp no longer matches. Repeat runs are no-ops.

Hash a release yourself with:

```bash
curl -sSLo /tmp/Antigravity.tar.gz \
  'https://storage.googleapis.com/antigravity-public/antigravity-hub/<version>/linux-x64/Antigravity.tar.gz'
sha256sum /tmp/Antigravity.tar.gz
```

Set `antigravity_checksum: ""` to skip verification.

## Variables

| Variable | Default | Description |
| --- | --- | --- |
| `antigravity_version` | `2.38.0-4725664708952064` | Release id from the upstream bucket. |
| `antigravity_platform` | mapped from `ansible_facts.architecture` | `linux-x64` / `linux-arm64`. |
| `antigravity_url` | built from version + platform | Override to use a mirror or a full URL. |
| `antigravity_checksum` | `sha256:7e4ab69b…` | Archive checksum; `""` disables verification. |
| `antigravity_archive_root` | `Antigravity-x64` | Top-level dir inside the tarball. |
| `antigravity_dest` | `/opt` | Parent of the install directory. |
| `antigravity_install_dir` | `/opt/Antigravity-x64` | Where the app is unpacked. |
| `antigravity_launcher` | `/usr/local/bin/antigravity` | Symlink on `PATH`. |
| `antigravity_icon` | `/usr/share/icons/hicolor/512x512/apps/antigravity.png` | Icon path. |
| `antigravity_desktop_file` | `/usr/share/applications/Antigravity.desktop` | Desktop entry to write. |
| `antigravity_download_dir` | `/var/cache/antigravity` | Archive cache directory. |
| `antigravity_archive` | `<download_dir>/Antigravity-<version>.tar.gz` | Cached archive path. |
| `antigravity_keep_archive` | `false` | Keep the cached tarball after a successful install. |
| `antigravity_install_stamp` | `<version> <checksum>` | Stamp content that marks an install as current. |
| `antigravity_setuid_sandbox` | `true` | `chmod 4755 root:root` on `chrome-sandbox` (needed on Ubuntu 24.04+ where unprivileged user namespaces are restricted). |
| `antigravity_force` | `false` | Re-download and reinstall even when the stamp matches. |

## Requirements

- `python3` on the target: the icon is extracted from `resources/app.asar` with
  `files/asar-extract.py`, because upstream ships no icon file next to the
  binary.
- `desktop-file-utils` for `desktop-file-validate` / `update-desktop-database`
  (installed by the role).

## Example

```yaml
- name: Setup Laptop
  hosts: localhost
  become: false
  roles:
    - antigravity
```

## Verify

```bash
/opt/Antigravity-x64/antigravity --version
ls -l /usr/local/bin/antigravity /usr/share/applications/Antigravity.desktop
desktop-file-validate /usr/share/applications/Antigravity.desktop
cat /opt/Antigravity-x64/.antigravity-stamp
ls -l /opt/Antigravity-x64/chrome-sandbox   # -rwsr-xr-x when the setuid sandbox is on
```
