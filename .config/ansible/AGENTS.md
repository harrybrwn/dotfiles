# Ansible Guidelines

## Misc

- Keep playbooks small and compose reusable roles from `roles/`.
- Make tasks idempotent and use descriptive names.
- Put host/group data in inventory; avoid hard-coding machine-specific values in roles.
- Keep secrets out of Git; use Ansible Vault or another secret manager.
- Test changes with `ansible-playbook --check` before applying them.
- For OS-specific role variables, store them in `roles/<role>/vars/<Ansible OS family>.yml` with a `default.yml` fallback, and load them using `include_vars: '{{ item }}'` with `with_first_found: ["{{ ansible_os_family }}.yml", "default.yml"]`.

## Development Rules

- Don't run any playbooks for testing unless explicitly told to.
- **Never** read files that could have a password or secret keys.
- **Never** read or grep `*.ovpn` files.

## Playbooks

Playbooks in `./playbooks/` are general playbooks but the playbooks in the root
are for local configuration management. Each local playbook is named according
to the hostname it should be run on (except `local.yml` that one is legacy).
