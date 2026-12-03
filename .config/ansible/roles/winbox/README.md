# winbox

Installs or updates [MikroTik WinBox](https://mikrotik.com/download/winbox) for
Linux from the upstream zip, and wires it up user-locally:

| Path | Purpose |
| --- | --- |
| `~/.local/share/winbox/` | Unpacked `WinBox` binary and `assets/` |
| `~/.local/bin/winbox` | Symlink on `PATH` |
| `~/.local/share/icons/WinBox.png` | Symlink to the bundled icon |
| `~/.local/share/applications/WinBox.desktop` | Application menu entry |

The role is user-local, so run it without `become`.

## Updating

With the default `winbox_version: latest` the current release is looked up on
the download page each run. The zip is cached in `~/.cache/winbox/` and verified
against the upstream `.sha256`; the install directory is only re-extracted when
that checksum changes, so repeat runs are no-ops. `winbox_force: true` forces a
re-download and re-extract.

## Variables

| Variable | Default | Description |
| --- | --- | --- |
| `winbox_version` | `latest` | Release to install, e.g. `4.5`. `latest` scrapes the current version from `winbox_download_page`. |
| `winbox_download_page` | `https://mikrotik.com/download/winbox` | Page used for version discovery. |
| `winbox_base_url` | `https://download.mikrotik.com/routeros/winbox` | Release asset base URL. |
| `winbox_install_dir` | `~/.local/share/winbox` | Where the archive is unpacked. |
| `winbox_launcher` | `~/.local/bin/winbox` | Symlink created on `PATH`. |
| `winbox_icon` | `~/.local/share/icons/WinBox.png` | Symlink to `assets/img/winbox.png`. |
| `winbox_desktop_file` | `~/.local/share/applications/WinBox.desktop` | Desktop entry to write. |
| `winbox_cache_dir` | `~/.cache/winbox` | Archive cache. |
| `winbox_force` | `false` | Re-download and re-extract even if unchanged. |

## Requirements

`unzip` (used by `ansible.builtin.unarchive`) and `desktop-file-utils`
(`desktop-file-validate`, `update-desktop-database`) must be installed.

## Example

```yaml
- name: Setup Laptop
  hosts: localhost
  become: false
  roles:
    - winbox

    # or pin a release
    - role: winbox
      winbox_version: '4.5'
```

## Verify

```bash
winbox --version
ls -l ~/.local/share/winbox ~/.local/bin/winbox ~/.local/share/icons/WinBox.png
desktop-file-validate ~/.local/share/applications/WinBox.desktop
```
