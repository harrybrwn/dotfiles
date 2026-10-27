---
name: ansible-doc
description: >
  Help with Ansible plugins by using ansible-doc to inspect module, lookup, and
  other plugin documentation, options, examples, return values, source files,
  snippets, and JSON metadata. Trigger when an Ansible plugin needs to be
  understood, configured, or debugged.
---

# Ansible plugin documentation

Use `ansible-doc` as the authoritative, version- and collection-aware source for
Ansible plugin documentation. Prefer the fully qualified collection name (FQCN),
especially for non-builtin plugins.

## Disable paging

`ansible-doc` uses Ansible's configured pager. Always disable it when collecting
output for analysis or displaying it through pi:

```sh
PAGER=cat ansible-doc ansible.builtin.stat
PAGER=cat ansible-doc --type lookup amazon.aws.ssm_parameter
```

`PAGER=cat` is a reliable one-command override and was verified with both module
and lookup documentation. The more Ansible-specific equivalent is
`ANSIBLE_PAGER=cat`; for a persistent project setting, use `pager = cat` in the
`[defaults]` section of `ansible.cfg`. Do not omit the pager override in scripts,
because the default is commonly `less`.

## Basic usage

```sh
# Module documentation (module is the default type)
PAGER=cat ansible-doc ansible.builtin.stat

# Documentation for a lookup plugin
PAGER=cat ansible-doc --type lookup amazon.aws.ssm_parameter

# List plugins, optionally filtered by namespace or collection
PAGER=cat ansible-doc --list
PAGER=cat ansible-doc --type lookup --list amazon.aws

# Find the source file for matching plugins
PAGER=cat ansible-doc --list_files amazon.aws

# Emit a playbook snippet for a module, lookup, or inventory plugin
PAGER=cat ansible-doc --snippet ansible.builtin.stat
PAGER=cat ansible-doc --type lookup --snippet amazon.aws.ssm_parameter

# Machine-readable documentation
PAGER=cat ansible-doc --json ansible.builtin.stat
```

The positional `plugin` argument is the plugin name to inspect. Without a plugin,
use `--list` (or `--metadata-dump` for internal metadata use).

## Important options

These are the options from the installed `ansible-doc --help`:

- `-t TYPE`, `--type TYPE`: select the plugin type. The default is `module`.
  Available types include `become`, `cache`, `callback`, `cliconf`, `connection`,
  `httpapi`, `inventory`, `lookup`, `netconf`, `shell`, `vars`, `module`,
  `strategy`, `test`, `filter`, `role`, and `keyword`.
- `-l`, `--list`: list available plugins; a supplied argument filters by
  namespace or full collection name.
- `-F`, `--list_files`: list plugin names and source files without summaries;
  a supplied argument filters by namespace or full collection name. This implies
  `--list`.
- `-s`, `--snippet`: show a playbook snippet. Supported for `inventory`,
  `lookup`, and `module` plugin types.
- `-j`, `--json`: emit documentation as JSON, useful for scripts and precise
  option/return-value inspection.
- `-M PATH`, `--module-path PATH`: prepend colon-separated module library paths;
  may be specified multiple times. This is mainly for local module discovery.
- `-r PATH`, `--roles-path PATH`: directory containing roles; may be specified
  multiple times.
- `-e ENTRY_POINT`, `--entry-point ENTRY_POINT`: select a role entry point.
- `--playbook-dir BASEDIR`: use this as the substitute playbook directory. It
  affects relative paths and discovery of `roles/`, `group_vars/`, and similar
  playbook-relative features.
- `-v`, `--verbose`: show debug messages; repeat it for more detail (up to the
  verbosity supported by the installed Ansible version).
- `--version`: show the Ansible version, config file, plugin search path,
  executable, and exit.
- `-h`, `--help`: show the installed command's help. Re-read this when Ansible
  is upgraded because options can vary by version.
- `--metadata-dump`: internal-use option that dumps JSON metadata for all entries
  and ignores other options. Avoid it for normal plugin investigation.
- `--no-fail-on-errors`: internal-use option used only with `--metadata-dump` to
  report errors in JSON instead of failing.

## How to read the output

For a module such as `ansible.builtin.stat`, look for:

- the plugin heading and source path;
- the short description;
- `OPTIONS`, including required options, aliases, choices, defaults, and types;
- `ATTRIBUTES`, such as check-mode and platform support;
- `SEE ALSO` links;
- `EXAMPLES`, which are usually the best guide to valid task syntax; and
- `RETURN VALUES`, including conditional availability, types, and sample values.

The installed `ansible.builtin.stat` documentation, for example, identifies
`path` as the required path-like option, shows options such as `follow` and
`get_checksum`, and documents a `stat` dictionary containing fields such as
`exists`, `isdir`, `islnk`, `mode`, `pw_name`, and `size`.

For a lookup such as `amazon.aws.ssm_parameter`, use `--type lookup`; otherwise
`ansible-doc` assumes `module` and may report that the plugin is missing. Its
output demonstrates lookup-specific details: positional lookup terms, options
such as `decrypt`, `region`, `profile`, `on_missing`, and `on_denied`, AWS
credential aliases/environment variables, requirements, notes about controller
context, and Jinja examples. Confirm the collection's installed version and
FQCN before relying on an option.

## Investigation workflow

1. Check the installed tool and search path:
   `PAGER=cat ansible-doc --version`.
2. Identify the plugin type and use its FQCN.
3. List or locate it if necessary:
   `PAGER=cat ansible-doc --type lookup --list amazon.aws` or
   `PAGER=cat ansible-doc --list_files amazon.aws`.
4. Read full documentation with `PAGER=cat ansible-doc --type TYPE PLUGIN`.
5. Use `--json` when extracting options programmatically, and `--snippet` when
   the user needs starter YAML/Jinja syntax.
6. Cross-check the plugin's examples, requirements, aliases, defaults, and
   version-specific notes before proposing a change.

If documentation is missing, verify the collection is installed and that the
plugin type is correct. Inspect the effective configuration with
`ansible-config dump` and use `--module-path`, `--roles-path`, or
`--playbook-dir` only when the plugin is intentionally outside the normal
search paths.
