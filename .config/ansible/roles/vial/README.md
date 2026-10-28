# vial

Installs a udev rule that gives the active user read/write access to the raw HID
(`hidraw`) interface of VIA/Vial compatible keyboards, so the browser
configurator can detect them without running as root.

## Variables

| Variable | Default | Description |
| --- | --- | --- |
| `vial_udev_rule_path` | `/etc/udev/rules.d/99-vial.rules` | Where the rule file is written (overwrites existing). |
| `vial_udev_mode` | `0660` | Default mode of the matched `hidraw` nodes. |
| `vial_udev_group` | `users` | Default group of the matched `hidraw` nodes. |
| `vial_keyboards` | *required* | List of `name`, `vendor`, `product` (optional `mode`, `group`) entries; the role asserts at least one is given. |

`vendor`/`product` are the lowercase 4 digit hex USB ids from `lsusb`; the
keyboard must be connected over USB (Bluetooth/wireless dongles use different
ids).

## Example

```yaml
roles:
  - role: vial
    vars:
      vial_keyboards:
        - name: RDR Rainy 75
          vendor: '320f'
          product: '5055'
```

## Verify

```bash
udevadm trigger --subsystem-match=hidraw   # or run the playbook handlers
getfacl /dev/hidraw*
```

The matched nodes should be `crw-rw---- root users` with a `user:<you>:rw-`
ACL. On the Rainy 75 the VIA endpoint is the interface whose report descriptor
uses Usage Page `0xff60` / Usage `0x61` (`/dev/hidraw7` at the time of writing;
numbering changes between replugs, so prefer `getfacl /dev/hidraw*`).
