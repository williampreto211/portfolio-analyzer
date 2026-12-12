"""
Generate app icons:
  - 1024×1024 PNG (master)
  - .icns bundle for macOS (.app)
  - apple-touch-icon variants for iOS Add-to-Home-Screen
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:
    print("Install Pillow: pip install Pillow")
    raise SystemExit(1)

ROOT = Path(__file__).parent
ICON_DIR = ROOT / "icons"
ICON_DIR.mkdir(exist_ok=True)


def make_icon(size: int = 1024) -> Image.Image:
    """Generate the master icon — gradient bg + chart bars + dollar sign."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded square background with gradient (simulate with 2 colors)
    radius = int(size * 0.22)
    bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(bg)
    bdraw.rounded_rectangle([(0, 0), (size, size)], radius=radius, fill=(37, 99, 235, 255))

    # Add subtle gradient overlay
    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    for y in range(size):
        alpha = int(60 * (1 - y / size))
        gdraw.line([(0, y), (size, y)], fill=(255, 255, 255, alpha))
    grad_masked = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([(0, 0), (size, size)], radius=radius, fill=255)
    bg.paste(grad, (0, 0), mask)

    img = bg

    # Chart bars (ascending — bullish)
    draw = ImageDraw.Draw(img)
    bar_w   = int(size * 0.085)
    base_y  = int(size * 0.78)
    bar_gap = int(size * 0.03)
    bar_left = int(size * 0.18)
    heights = [0.18, 0.30, 0.24, 0.42, 0.52]
    for i, hf in enumerate(heights):
        x = bar_left + i * (bar_w + bar_gap)
        y = base_y - int(size * hf)
        color = (255, 255, 255, 220) if i < len(heights)-1 else (134, 239, 172, 255)
        draw.rounded_rectangle([(x, y), (x + bar_w, base_y)], radius=int(bar_w*0.2), fill=color)

    # Trend arrow on top
    line_pts = []
    for i, hf in enumerate(heights):
        x = bar_left + i * (bar_w + bar_gap) + bar_w // 2
        y = base_y - int(size * hf) - int(size * 0.02)
        line_pts.append((x, y))
    # Draw thick polyline by overlaying multiple width lines
    for w in range(int(size * 0.014), 0, -3):
        draw.line(line_pts, fill=(255, 255, 255, 240), width=w, joint="curve")

    # Final arrow head
    if len(line_pts) >= 2:
        last = line_pts[-1]
        arrow_size = int(size * 0.05)
        draw.polygon([
            (last[0] + arrow_size, last[1] - arrow_size//2),
            (last[0] - arrow_size//2, last[1] - arrow_size),
            (last[0] - arrow_size//2, last[1] + arrow_size),
        ], fill=(255, 255, 255, 250))

    return img


def export_pngs(master: Image.Image):
    """Export the apple-touch-icon variants."""
    sizes = [180, 192, 256, 512, 1024]
    paths = {}
    for s in sizes:
        out = ICON_DIR / f"icon-{s}.png"
        master.resize((s, s), Image.LANCZOS).save(out, "PNG")
        paths[s] = out
        print(f"  → {out.name}")
    return paths


def make_icns(master: Image.Image) -> Path:
    """Generate macOS .icns using iconutil."""
    iconset = ICON_DIR / "icon.iconset"
    iconset.mkdir(exist_ok=True)
    spec = [
        (16, "icon_16x16.png"),    (32, "icon_16x16@2x.png"),
        (32, "icon_32x32.png"),    (64, "icon_32x32@2x.png"),
        (128, "icon_128x128.png"), (256, "icon_128x128@2x.png"),
        (256, "icon_256x256.png"), (512, "icon_256x256@2x.png"),
        (512, "icon_512x512.png"), (1024, "icon_512x512@2x.png"),
    ]
    for s, name in spec:
        master.resize((s, s), Image.LANCZOS).save(iconset / name, "PNG")
    icns_path = ICON_DIR / "AppIcon.icns"
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(icns_path)],
                    check=True)
    # Clean iconset dir
    for f in iconset.iterdir(): f.unlink()
    iconset.rmdir()
    print(f"  → {icns_path.name}")
    return icns_path


def main():
    print("Generating master icon (1024×1024)…")
    master = make_icon(1024)
    master.save(ICON_DIR / "icon-master.png", "PNG")
    print("Exporting PNG variants…")
    export_pngs(master)
    print("Building .icns for macOS…")
    make_icns(master)
    print("Done.")


if __name__ == "__main__":
    main()
