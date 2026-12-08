"""Draws the djo022 stamp: round gradient badge with the name, for Discord's small image."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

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
ImageDraw.Draw(mask).ellipse([8, 8, S - 8, S - 8], fill=255)
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
img.paste(grad, (0, 0), mask)
d = ImageDraw.Draw(img)
d.ellipse([70, 70, S - 70, S - 70], outline=(255, 255, 255, 230), width=22)  # inner ring
black = "C:/Windows/Fonts/seguibl.ttf"
f_big = ImageFont.truetype(black, 330)
f_small = ImageFont.truetype(black, 250)
def center(text, font, y):
    w = d.textbbox((0, 0), text, font=font)[2]
    d.text(((S - w) / 2, y), text, font=font, fill="white")
center("djo", f_big, 170)
center("022", f_small, 520)
img.save(out / "stamp.png")
print("ok")
