"""Generate realistic chat-style screenshots with Pillow (used by tests; run directly to write demo PNGs)."""
import io, os, sys, textwrap
from PIL import Image, ImageDraw, ImageFont, ImageOps

_FONT_CANDIDATES = [
    (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]
F, FB = next(((regular, bold) for regular, bold in _FONT_CANDIDATES
              if os.path.isfile(regular) and os.path.isfile(bold)), (None, None))


def _font(path, size):
    return ImageFont.truetype(path, size) if path else ImageFont.load_default(size=size)

def chat(lines, width=1080, dark=False, size=40, status="10:42", bubble=None):
    font, fontb, small = _font(F, size), _font(FB, size), _font(F, int(size*0.7))
    bg = (11, 20, 26) if dark else (236, 229, 221)
    bub = bubble or ((31, 44, 52) if dark else (255, 255, 255))
    fg = (233, 237, 239) if dark else (17, 27, 33)
    wrapped = []
    for l in lines:
        wrapped += textwrap.wrap(l, width=int(width/ (size*0.62)) - 6) or [""]
    h = 200 + len(wrapped) * int(size*1.45) + 160
    im = Image.new("RGB", (width, h), bg); d = ImageDraw.Draw(im)
    d.rectangle([0,0,width,90], fill=(7,94,84) if not dark else (31,44,52))
    d.text((30,25), status, font=small, fill=(255,255,255))
    d.text((width-220,25), "4G  87%", font=small, fill=(255,255,255))
    d.rectangle([0,90,width,170], fill=(18,140,126) if not dark else (31,44,52))
    d.text((120,105), "+92 300 1234567", font=fontb, fill=(255,255,255))
    top = 210; bh = len(wrapped)*int(size*1.45)+50
    d.rounded_rectangle([40, top, width-120, top+bh], radius=24, fill=bub)
    y = top + 25
    for l in wrapped:
        d.text((70, y), l, font=font, fill=fg); y += int(size*1.45)
    d.text((width-260, top+bh-38), "10:41", font=small, fill=(120,130,135))
    d.rectangle([0,h-110,width,h], fill=bg)
    d.rounded_rectangle([30,h-95,width-30,h-25], radius=35, fill=bub)
    d.text((70,h-80), "Type a message", font=small, fill=(130,140,145))
    return im

def to_bytes(im, fmt="PNG", **kw):
    b = io.BytesIO(); im.save(b, format=fmt, **kw); return b.getvalue()

ENG = ["Congratulations! You have won Rs. 5,000,000 in the Jazz lottery.",
       "To claim your prize send your CNIC and OTP now. Click http://bit.ly/claim-prize today."]
ROMAN = ["Aapka account block ho gaya hai. Foran apna PIN bhejein warna account band ho jayega."]

if __name__ == "__main__":
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    chat(ENG).save(f"{out}/english_light.png")
    chat(ENG, dark=True).save(f"{out}/english_dark.png")
    chat(ROMAN).save(f"{out}/roman_urdu_light.png")
    chat(ENG, width=420, size=17).save(f"{out}/english_small.png")


def noise_image(w=900, h=500, seed=7):
    import random
    rnd = random.Random(seed)
    im = Image.new("RGB", (w, h)); px = im.load()
    for x in range(w):
        for y in range(h):
            v = rnd.randint(90, 170); px[x, y] = (v, v, v)
    return im

def blank(w=800, h=600, color=(255, 255, 255)):
    return Image.new("RGB", (w, h), color)

def low_contrast(lines, width=1000, fade=0.82):
    """Faded screenshot: text barely darker than the background (std-dev of luminance ~ 12)."""
    im = chat(lines, width=width)
    return Image.blend(im, Image.new("RGB", im.size, (205, 205, 205)), fade)
