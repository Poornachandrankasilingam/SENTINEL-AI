"""Generate clean PNG and ICO icons for Tauri 2 desktop bundle without external image dependencies."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path


def _make_rgba_shield(size: int) -> bytes:
    """Render a crisp dark-navy shield emblem into RGBA raw pixel bytes."""
    pixels = bytearray()
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    radius = size * 0.44

    for y in range(size):
        for x in range(size):
            dx = (x - cx) / radius
            dy = (y - cy) / radius
            # Rounded square background + centered blue shield silhouette
            in_bg = abs(dx) <= 1.05 and abs(dy) <= 1.05
            in_shield = (
                abs(dx) <= 0.62
                and dy >= -0.62
                and dy <= (0.68 - 0.55 * (abs(dx) ** 1.4))
            )
            inner_shield = (
                abs(dx) <= 0.42
                and dy >= -0.42
                and dy <= (0.45 - 0.50 * (abs(dx) ** 1.4))
            )
            if inner_shield:
                pixels.extend((59, 130, 246, 255))  # #3B82F6
            elif in_shield:
                pixels.extend((96, 165, 250, 255))  # #60A5FA
            elif in_bg:
                pixels.extend((11, 17, 32, 255))    # #0B1120
            else:
                pixels.extend((0, 0, 0, 0))
    return bytes(pixels)


def _encode_png(size: int, rgba: bytes) -> bytes:
    """Encode raw RGBA bytes as a valid PNG file."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw_rows = b"".join(
        b"\x00" + rgba[row * size * 4 : (row + 1) * size * 4] for row in range(size)
    )
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw_rows, level=9))
        + chunk(b"IEND", b"")
    )


def _encode_ico(png_256: bytes, png_32: bytes) -> bytes:
    """Pack 32x32 and 256x256 PNG images into a valid Windows ICO container."""
    header = struct.pack("<HHH", 0, 1, 2)
    offset1 = 6 + 16 * 2
    offset2 = offset1 + len(png_32)
    entry1 = struct.pack("<BBBBHHII", 32, 32, 0, 0, 1, 32, len(png_32), offset1)
    entry2 = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png_256), offset2)
    return header + entry1 + entry2 + png_32 + png_256


def main() -> None:
    icons_dir = Path(__file__).resolve().parent.parent / "desktop" / "src-tauri" / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)

    png32 = _encode_png(32, _make_rgba_shield(32))
    png128 = _encode_png(128, _make_rgba_shield(128))
    png256 = _encode_png(256, _make_rgba_shield(256))
    ico = _encode_ico(png256, png32)

    (icons_dir / "32x32.png").write_bytes(png32)
    (icons_dir / "128x128.png").write_bytes(png128)
    (icons_dir / "icon.ico").write_bytes(ico)
    print(f"Generated Tauri icons in {icons_dir}")


if __name__ == "__main__":
    main()
