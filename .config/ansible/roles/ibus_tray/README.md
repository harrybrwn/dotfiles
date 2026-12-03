# ibus_tray

Hides the IBus panel icon (the "EN" / current input source applet) from the
system tray, so it no longer shows up in polybar's `internal/tray` module.

The IBus panel (`ibus-ui-gtk3`) docks into whatever XEmbed systray host is
running. Polybar has no per-client allow/deny list, so the icon has to be turned
off in IBus itself:

```bash
gsettings set org.freedesktop.ibus.panel show-icon-on-systray false
ibus-daemon -drx
```

Hiding the icon does not disable IBus: engines, candidate windows and the XIM
server keep working, and `ibus-setup` can still be opened from a launcher.
`[module/xkeyboard]` in polybar is a tray-free alternative for showing the
current layout.

## Variables

| Variable | Default | Description |
| --- | --- | --- |
| `ibus_tray_revert` | `false` | Revert switch: `true` sets `show-icon-on-systray` back to `true`, restoring the "EN" icon in the tray. |
| `ibus_tray_show_icon` | `{{ not (ibus_tray_revert \| bool) }}` | Desired value of `show-icon-on-systray`; override to bypass the revert switch. |
| `ibus_tray_restart` | `true` | Restart `ibus-daemon` when the value changed (the panel only reads it at startup). |
| `ibus_tray_restart_args` | `-drx` | Arguments for the restart (`-d` daemonize, `-r` restart panel, `-x` XIM server). |

The role ends early if the `org.freedesktop.ibus.panel` schema is missing, i.e.
when IBus is not installed. It only restarts `ibus-daemon` if it is already
running, and the restart is skipped when nothing changed, so re-running is a
noop.

## Example

```yaml
roles:
  - ibus_tray
```

Revert (re-enable the "EN" icon):

```bash
ansible-playbook local.yml --limit localhost -e ibus_tray_revert=true
```

## Verify

```bash
gsettings get org.freedesktop.ibus.panel show-icon-on-systray   # false = hidden
xwininfo -tree -id "$(xdotool search --class polybar | head -1)" | grep ibus
```

The second command lists the tray clients embedded in the bar; `ibus-ui-gtk3`
should not appear while the role has the icon hidden.
