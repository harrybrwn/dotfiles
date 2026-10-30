"""Filters used by the github_release role."""

from __future__ import annotations

from fnmatch import fnmatch


def github_release_glob(names, pattern):
    """Return the items in ``names`` matching the shell-style ``pattern``.

    Backed by :func:`fnmatch.fnmatch`, so ``*``, ``?`` and ``[seq]`` behave as
    glob wildcards.
    """
    return [name for name in names if fnmatch(name, pattern)]


class FilterModule:
    """Expose the role's filters to Ansible."""

    def filters(self):
        return {"github_release_glob": github_release_glob}
