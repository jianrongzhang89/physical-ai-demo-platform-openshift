"""Reproduce the PNG tIME metadata in the recorded ROS package, checking each full file."""
import hashlib
from pathlib import Path
import struct
import sys
import zlib


def restore(data, expected):
    if hashlib.sha256(data).hexdigest() == expected:
        return data
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("expected PNG data")
    offset = 8
    while offset + 12 <= len(data):
        size = int.from_bytes(data[offset:offset + 4], "big")
        if data[offset + 4:offset + 8] == b"tIME" and size == 7:
            # ros-jazzy-rmf-building-map-tools 1.9.2-1noble.20260912.163618
            chunk = b"tIME" + struct.pack(">H5B", 2026, 9, 12, 16, 36, 18)
            result = data[:offset + 4] + chunk + struct.pack(">I", zlib.crc32(chunk)) + data[offset + 19:]
            if hashlib.sha256(result).hexdigest() == expected:
                return result
            break
        offset += size + 12
    raise ValueError("texture differs beyond the recorded PNG timestamp")


if __name__ == "__main__":
    root, manifest = map(Path, sys.argv[1:])
    for line in manifest.read_text().splitlines():
        expected, path = line.split("  ", 1)
        if Path(path).name in {"concrete2.png", "red_tiles.png", "brown_marble.png"}:
            file = root / Path(path).relative_to("/opt/ros2-demo/hotel-assets")
            file.write_bytes(restore(file.read_bytes(), expected))
