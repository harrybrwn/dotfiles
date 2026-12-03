# goreleaser

Installs [GoReleaser](https://goreleaser.com), the release automation tool for
Go projects, from the upstream GitHub release tarball.

Each release archive is verified against the `checksums.txt` published with the
same release, so no unsigned payload is installed. The archive is cached per
version under `goreleaser_cache_dir`, and the role is a no-op when the requested
version is already installed.

## Variables

| Variable | Default | Description |
| --- | --- | --- |
| `goreleaser_version` | `2.20.3` | Release tag (with or without a leading `v`). Use `latest` to resolve the newest release on every run. |
| `goreleaser_repo` | `goreleaser/goreleaser` | GitHub repository publishing the releases. |
| `goreleaser_asset_os` | `Linux` (`Darwin` on macOS) | Release asset platform. `Linux_*` and `Darwin_*` archives are supported; Windows is a `.zip` and not handled. |
| `goreleaser_install_dir` | `~/.local/bin` | Directory the binary is installed into. |
| `goreleaser_cache_dir` | `~/.cache/goreleaser` | Cache for downloaded and extracted archives. |
| `goreleaser_force` | `false` | Re-download and reinstall even when the version is current. |
| `goreleaser_become` | `false` | Use privilege escalation (needed for `/usr/local/bin`). |
| `goreleaser_owner` / `goreleaser_group` | empty | Ownership of the installed binary. |

Architectures are mapped from `ansible_architecture` in `vars/main.yml`
(`x86_64`, `arm64`/`aarch64`, `armv7`, `i386`, `loong64`, `ppc64`, `riscv64`).
macOS uses the universal `Darwin_all` archive.

## Examples

```yaml
roles:
  - goreleaser

  - role: goreleaser
    goreleaser_version: '2.20.3'

  - role: goreleaser
    goreleaser_install_dir: /usr/local/bin
    goreleaser_become: true
```

## Notes

- Shell completions and the man page shipped in the archive are left in the
  cache at `<goreleaser_cache_dir>/<version>/extract/`; copy them into
  `~/.local/share/bash-completion/completions/goreleaser` (or the equivalent)
  if wanted.
- The role does not install the Go toolchain. GoReleaser can build in Docker or
  from a local toolchain depending on your `.goreleaser.yaml`.
