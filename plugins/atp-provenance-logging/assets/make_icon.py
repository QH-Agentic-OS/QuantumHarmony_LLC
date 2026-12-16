# Renders .claude-plugin/icon.png (1024 px). Usage: python3 assets/make_icon.py .claude-plugin/icon.png
from PIL import Image, ImageDraw, ImageFilter
S = 2048; OUT = 1024
def lerp(a, b, t): return tuple(int(a[i] + (b[i]-a[i])*t) for i in range(len(a)))
CYAN, EMER = (34, 211, 238), (52, 211, 153)
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
# background: rounded square, deep slate with radial glow
bg = Image.new("RGBA", (S, S), (2, 6, 23, 255))
glow = Image.new("L", (S, S), 0); ImageDraw.Draw(glow).ellipse((S*0.15, S*0.1, S*0.85, S*0.8), fill=90)
glow = glow.filter(ImageFilter.GaussianBlur(S*0.12))
bg = Image.composite(Image.new("RGBA", (S, S), (14, 50, 70, 255)), bg, glow)
mask = Image.new("L", (S, S), 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, S-1, S-1), radius=int(S*0.22), fill=255)
img.paste(bg, (0, 0), mask)
# gradient layer used to colour all line art
grad = Image.new("RGBA", (S, S))
gd = ImageDraw.Draw(grad)
for y in range(S): gd.line([(0, y), (S, y)], fill=lerp(CYAN, EMER, y/S) + (255,))
art = Image.new("L", (S, S), 0); d = ImageDraw.Draw(art)
cx = S // 2
# shield outline
top, bot, w = int(S*0.17), int(S*0.86), int(S*0.30)
shield = [(cx, top), (cx+w, top+int(S*0.08)), (cx+w, int(S*0.50)), (cx, bot), (cx-w, int(S*0.50)), (cx-w, top+int(S*0.08))]
def shield_poly(w, top, mid, bot):
    return [(cx, top), (cx+w, top+int(S*0.075)), (cx+w, mid), (cx, bot), (cx-w, mid), (cx-w, top+int(S*0.075))]
d.polygon(shield_poly(int(S*0.30), int(S*0.15), int(S*0.50), int(S*0.875)), fill=255)
t = int(S*0.036)
d.polygon(shield_poly(int(S*0.30)-t, int(S*0.15)+int(t*1.15), int(S*0.50)-int(t*0.4), int(S*0.875)-int(t*1.55)), fill=0)
# provenance tree: one root, three children, chained
root = (cx, int(S*0.33)); kids = [(cx-int(S*0.15), int(S*0.56)), (cx, int(S*0.56)), (cx+int(S*0.15), int(S*0.56))]
lw = int(S*0.022)
for k in kids: d.line([root, k], fill=255, width=lw)
d.line([kids[0], kids[2]], fill=255, width=lw)
def node(c, r): d.ellipse((c[0]-r, c[1]-r, c[0]+r, c[1]+r), fill=255)
node(root, int(S*0.055))
for k in kids: node(k, int(S*0.04))
# check mark under the tree
c0 = (cx-int(S*0.065), int(S*0.675)); c1 = (cx-int(S*0.012), int(S*0.728)); c2 = (cx+int(S*0.075), int(S*0.641))
d.line([c0, c1, c2], fill=255, width=int(S*0.03), joint="curve")
for p in (c0, c1, c2):
    r = int(S*0.015); d.ellipse((p[0]-r, p[1]-r, p[0]+r, p[1]+r), fill=255)
img.paste(grad, (0, 0), art)
img = img.resize((OUT, OUT), Image.LANCZOS)
img.save(__import__("sys").argv[1] if len(__import__("sys").argv) > 1 else "icon.png", optimize=True)
print("ok")
