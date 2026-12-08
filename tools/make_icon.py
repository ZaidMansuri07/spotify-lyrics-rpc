"""Draws the app icon: pink-to-violet rounded square with a music note and lyric lines."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

S = 1024
out = Path(__file__).resolve().parent.parent / "assets"

grad = Image.new("RGB", (S, S))
px = grad.load()
a, b = (255, 79, 154), (139, 92, 246)
for y in range(S):
    for x in range(S):
        t = (x + y) / (2 * S)
        px[x, y] = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([40, 40, S - 40, S - 40], radius=230, fill=255)
icon = Image.new("RGBA", (S, S), (0, 0, 0, 0))
icon.paste(grad, (0, 0), mask)

d = ImageDraw.Draw(icon)
W = (255, 255, 255, 255)
# music note
d.ellipse([230, 560, 430, 730], fill=W)
d.rectangle([380, 250, 430, 650], fill=W)
d.polygon([(380, 250), (560, 300), (560, 390), (430, 350)], fill=W)
# lyric lines
for i, (y, w) in enumerate([(430, 300), (540, 220), (650, 260)]):
    alpha = 255 if i == 0 else 150
    d.rounded_rectangle([560, y, 560 + w, y + 56], radius=28, fill=(255, 255, 255, alpha))

icon.save(out / "icon.png")
icon.resize((256, 256), Image.LANCZOS).save(
    out / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("ok")
