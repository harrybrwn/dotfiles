#!/usr/bin/env python3
"""Extract a single member from an Electron asar archive.

Antigravity ships no icon outside of resources/app.asar, so the desktop entry's
icon is pulled out of the archive's index instead of being vendored in this
repository.

Usage:
    asar-extract.py <archive.asar> <member> <output>

<member> is the path inside the archive, e.g. /icon.png.
"""

import argparse
import json
import struct
import sys


def load_index(handle, path):
    """Read the JSON index and return it with the offset of the data area."""
    header = handle.read(16)
    if len(header) < 16:
        sys.exit(f"{path}: too short to be an asar archive")

    json_size = struct.unpack("<I", header[12:16])[0]
    raw = handle.read(json_size)
    if len(raw) != json_size:
        sys.exit(f"{path}: truncated asar header")

    index = json.loads(raw.decode("utf-8"))
    # File payloads start after the header, padded to a 4-byte boundary.
    data_start = ((16 + json_size + 3) // 4) * 4
    return index, data_start


def find_entry(index, member):
    node = index
    for part in [p for p in member.split("/") if p]:
        try:
            node = node["files"][part]
        except KeyError:
            sys.exit(f"member {member!r} not found in archive")
    if "files" in node or "offset" not in node:
        sys.exit(f"member {member!r} is not a regular file")
    return node


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", help="path to the .asar archive")
    parser.add_argument("member", help="member to extract, e.g. /icon.png")
    parser.add_argument("output", help="file to write the member to")
    args = parser.parse_args()

    with open(args.archive, "rb") as handle:
        index, data_start = load_index(handle, args.archive)
        entry = find_entry(index, args.member)
        size = int(entry["size"])
        handle.seek(data_start + int(entry["offset"]))
        data = handle.read(size)

    if len(data) != size:
        sys.exit(f"{args.archive}: truncated member {args.member!r}")

    with open(args.output, "wb") as output:
        output.write(data)


if __name__ == "__main__":
    main()
