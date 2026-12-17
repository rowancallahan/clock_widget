"""Contact sheet of the v2 furniture previews: python scene/interior/furniture2_sheet.py  ->  scene/previews/furniture2_sheet.png"""
import os
from PIL import Image, ImageDraw
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "previews")
N = ["room_2030", "chair2", "chair_seat", "desk_grazing", "desk_above", "cork", "cork_macro", "lamp2"]
ims = [Image.open(os.path.join(D, f"furniture2_{n}.png")).convert("RGB") for n in N]
W = 640; cols = 3
th = [im.resize((W, round(im.height * W / im.width))) for im in ims]
H = max(t.height for t in th)
sheet = Image.new("RGB", (W * cols, H * ((len(th) + cols - 1) // cols)), (20, 20, 20))
d = ImageDraw.Draw(sheet)
for k, (t, n) in enumerate(zip(th, N)):
    x, y = (k % cols) * W, (k // cols) * H
    sheet.paste(t, (x, y)); d.rectangle((x, y, x + 8 * len(n) + 10, y + 16), fill=(0, 0, 0)); d.text((x + 5, y + 3), n, fill=(255, 255, 255))
sheet.save(os.path.join(D, "furniture2_sheet.png"))
print("sheet", sheet.size)
