# drawio

Install [draw.io Desktop](https://github.com/jgraph/drawio-desktop) from the
upstream GitHub release `.deb` package. Intended for Debian/Ubuntu hosts.

The role resolves the release version (or uses the pinned `drawio_version`),
compares it against the version reported by `dpkg-query`, and only downloads and
installs the `.deb` when it differs. The downloaded package is removed after a
successful install.

## Requirements

- `ansible.builtin.apt` (Debian/Ubuntu)
- The local `github_release` role (used to download the asset)

## Role variables

| Variable | Default | Description |
| --- | --- | --- |
| `drawio_version` | `latest` | Release to install. `latest` resolves the newest GitHub release on every run; pin e.g. `32.8.0` for reproducibility. A leading `v` is accepted. |
| `drawio_github_repo` | `jgraph/drawio-desktop` | Repository that publishes the release assets. |
| `drawio_package` | `drawio` | Package name reported by `dpkg-query`, used for the installed check. |
| `drawio_deb_arch` | derived from `ansible_facts.architecture` | Debian architecture in the asset name (`amd64`, `arm64`). |
| `drawio_deb_path` | `/tmp/drawio-<version>-<arch>.deb` | Where the `.deb` is staged before installation. |
| `drawio_github_token` | `""` | Optional token for the GitHub API call made when tracking `latest`. |

## Example

```yaml
roles:
  - drawio

  - role: drawio
    drawio_version: 32.8.0
```

## License

MIT
