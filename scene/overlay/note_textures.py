from PIL import Image, ImageDraw, ImageFont
F = ImageFont.truetype("/home/user/clock_widget/scene/overlay/Caveat.ttf", 170)
PAPER = [(240, 200, 70), (235, 125, 105), (95, 180, 180), (150, 190, 120)]
TODO = ["call\nthe vet", "pay rent", "train\ntickets", "gym 6pm"]
for i, (c, t) in enumerate(zip(PAPER, TODO)):
    im = Image.new("RGB", (512, 512), c); d = ImageDraw.Draw(im)
    d.multiline_text((256, 262), t, font=F, fill=(25, 25, 45), anchor="mm", align="center", spacing=-25)
    im.save(f"big{i}.png")
