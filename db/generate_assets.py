"""Create optimized logo derivatives and favicon assets from the existing root logo.png."""
from base64 import b64encode
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

root = Path(__file__).resolve().parents[1]
out = root / "app" / "static" / "img"
source_path = root / "logo.png"
if not source_path.exists():
    raise FileNotFoundError(f"Missing source logo: {source_path}")

source = Image.open(source_path).convert("RGBA")
alpha_bbox = source.getchannel("A").getbbox()
if not alpha_bbox:
    raise ValueError("logo.png has no visible pixels")

left, top, right, bottom = alpha_bbox
padding = max(12, round(max(right - left, bottom - top) * 0.06))
left = max(0, left - padding)
top = max(0, top - padding)
right = min(source.width, right + padding)
bottom = min(source.height, bottom + padding)
cropped = source.crop((left, top, right, bottom))
side = max(cropped.size)
square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
square.alpha_composite(cropped, ((side - cropped.width) // 2, (side - cropped.height) // 2))

logo_1024 = square.resize((1024, 1024), Image.Resampling.LANCZOS)
logo_2048 = square.resize((2048, 2048), Image.Resampling.LANCZOS)
logo_1024.save(out / "logo.png", optimize=True)
logo_1024.save(out / "logo-1024.png", optimize=True)
logo_2048.save(out / "logo-2048.png", optimize=True)


def icon_canvas(size):
    canvas = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    radius = max(3, round(size * 0.18))
    mask = Image.new("L", (size, size), 0)
    mask = ImageOps.expand(mask, border=0)
    from PIL import ImageDraw
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    canvas.putalpha(mask)
    mark = logo_1024.resize((round(size * 0.82), round(size * 0.82)), Image.Resampling.LANCZOS)
    canvas.alpha_composite(mark, ((size - mark.width) // 2, (size - mark.height) // 2))
    return canvas


for size, names in [
    (16, ("favicon-16.png", "favicon-16x16.png")),
    (32, ("favicon-32.png", "favicon-32x32.png")),
    (180, ("apple-touch-icon.png",)),
    (192, ("icon-192.png", "android-chrome-192x192.png")),
    (512, ("icon-512.png", "android-chrome-512x512.png")),
]:
    icon = icon_canvas(size)
    for name in names:
        icon.save(out / name, optimize=True)

icon_canvas(32).save(out / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
svg_buffer = BytesIO()
icon_canvas(64).save(svg_buffer, format="PNG", optimize=True)
encoded = b64encode(svg_buffer.getvalue()).decode("ascii")
(out / "favicon.svg").write_text(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="VitiaConnect favicon">'
    f'<image href="data:image/png;base64,{encoded}" width="64" height="64"/></svg>',
    encoding="utf-8",
)
print("Logo and favicon assets generated from", source_path)
