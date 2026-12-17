# Make note textures: handwriting on paper colour. usage: python3 tex.py
from PIL import Image, ImageDraw, ImageFont
F = ImageFont.truetype("/home/user/clock_widget/scene/overlay/Caveat.ttf", 125)
PAPER = [(250, 232, 120), (245, 170, 190), (160, 215, 240), (190, 235, 150)]
TODO = ["call\nthe vet", "pay\nrent", "book\ntrain", "gym\n6 pm"]
for i, (c, t) in enumerate(zip(PAPER, TODO)):
    im = Image.new("RGB", (512, 512), c); d = ImageDraw.Draw(im)
    d.multiline_text((256, 262), t, font=F, fill=(30, 40, 95), anchor="mm", align="center", spacing=-20)
    im.save(f"note{i}.png")
