"""Tug'ilgan kun egasining rasmi va ismi bilan animatsion tabrik (ovozsiz MP4)."""

import math
import os
import random
import tempfile
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

FONT = Path(__file__).resolve().parents[1] / "assets" / "PlayfairDisplay.ttf"
W, H = 720, 900
FPS = 24
FRAMES = FPS * 5  # barcha harakatlar shu davrda to'liq aylanadi: video uzluksiz takrorlanadi
CENTER = (W // 2, 330)
PHOTO = 400

# (yuqori rang, pastki rang, konfetti va sharlar)
THEMES = [
    ((62, 18, 84), (18, 8, 40), [(255, 205, 90), (255, 105, 150), (150, 120, 255), (255, 255, 255)]),
    ((10, 66, 84), (5, 18, 42), [(255, 205, 90), (70, 210, 200), (255, 130, 110), (255, 255, 255)]),
    ((112, 22, 52), (34, 6, 26), [(255, 205, 90), (255, 150, 170), (255, 120, 70), (255, 255, 255)]),
]
GOLD, GOLD_LIGHT = (240, 190, 90), (255, 248, 215)


@lru_cache(maxsize=64)
def font(size):
    result = ImageFont.truetype(str(FONT), size)
    result.set_variation_by_axes([700])
    return result


def circle_mask(size):
    mask = Image.new("L", (size * 3, size * 3))
    ImageDraw.Draw(mask).ellipse((0, 0, size * 3 - 1, size * 3 - 1), fill=255)
    return mask.resize((size, size), Image.LANCZOS)


def portrait(photo_path, name, theme):
    if photo_path:
        image = ImageOps.exif_transpose(Image.open(photo_path)).convert("RGB")
        # Yuz odatda rasmning yuqori qismida bo'ladi
        image = ImageOps.fit(image, (PHOTO, PHOTO), Image.LANCZOS, centering=(0.5, 0.3))
    else:
        image = Image.new("RGB", (PHOTO, PHOTO), tuple(min(255, c + 45) for c in theme[0]))
        initials = "".join(word[0] for word in name.split()[:2]).upper()
        ImageDraw.Draw(image).text((PHOTO / 2, PHOTO / 2), initials, font=font(170), fill=GOLD_LIGHT, anchor="mm")
    size = PHOTO + 28
    result = Image.new("RGBA", (size, size))
    result.paste(Image.new("RGB", (size, size), GOLD), (0, 0), circle_mask(size))
    dark = PHOTO + 12
    result.paste(Image.new("RGB", (dark, dark), theme[1]), (8, 8), circle_mask(dark))
    result.paste(image, (14, 14), circle_mask(PHOTO))
    return result


def background(theme):
    top, bottom, _ = theme
    gradient = Image.linear_gradient("L").resize((W, H))
    image = Image.composite(Image.new("RGB", (W, H), bottom), Image.new("RGB", (W, H), top), gradient)
    glow = ImageOps.invert(Image.radial_gradient("L")).resize((900, 900)).point(lambda v: max(0, v - 128) * 2 // 3)
    image.paste(Image.new("RGB", (900, 900), GOLD), (CENTER[0] - 450, CENTER[1] - 450), glow)
    return image


def rays():
    """12 ta bir xil nur: 30 gradusga burilsa, boshlang'ich holatga qaytadi."""
    size = 1000
    mask = Image.new("L", (size, size))
    draw = ImageDraw.Draw(mask)
    for i in range(12):
        draw.pieslice((0, 0, size, size), i * 30, i * 30 + 13, fill=60)
    # 128 dan ayirish: nur rasm chetiga yetmay so'nadi, chok ko'rinmaydi
    fade = ImageOps.invert(Image.radial_gradient("L")).resize((size, size)).point(lambda v: max(0, v - 128) * 2)
    return ImageChops.multiply(mask, fade).filter(ImageFilter.GaussianBlur(2))


def fit_lines(name):
    """Ismni bir yoki ikki qatorga sig'adigan eng katta shriftda joylaydi."""
    words = name.split()
    options = [[name]] + [[" ".join(words[:i]), " ".join(words[i:])] for i in range(1, len(words))]
    for size in range(68, 13, -2):
        for lines in options:
            if size > 46 or len(lines) > 1 or len(words) == 1:
                if max(font(size).getlength(line) for line in lines) <= W - 90:
                    return lines, size
    return [name[:40] + "…"], 24


def text_layers(name, age):
    """Oq matn rasmi va tillarang ism niqobi."""
    white = Image.new("L", (W, H))
    gold = Image.new("L", (W, H))
    ImageDraw.Draw(white).text((W / 2, 610), "Tug‘ilgan kuningiz muborak!", font=font(42), fill=255, anchor="mm")
    lines, size = fit_lines(name)
    y = 700 if len(lines) == 1 else 680
    for line in lines:
        ImageDraw.Draw(gold).text((W / 2, y), line, font=font(size), fill=255, anchor="mm")
        y += size + 12
    if age:
        ImageDraw.Draw(white).text((W / 2, 815), f"{age} yosh", font=font(46), fill=255, anchor="mm")
    return white, gold


def confetti(rng, colors):
    """Havoda aylanayotgan qog'ozchalar: har biriga oldindan chizilgan kadrlar."""
    pieces = []
    for _ in range(85):
        color, length = rng.choice(colors), rng.randint(12, 22)
        angle, spin = rng.random() * math.tau, rng.choice([-1, 1])
        sprites = []
        for step in range(24):
            turn = math.tau * step / 24
            half, width = length * 2, max(2, abs(math.cos(turn)) * length)
            a = angle + spin * turn
            dx, dy = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
            corners = [
                (60 + sx * half * dx[0] + sy * width * dy[0], 60 + sx * half * dx[1] + sy * width * dy[1])
                for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))
            ]
            tile = Image.new("RGBA", (120, 120), color + (0,))
            ImageDraw.Draw(tile).polygon(corners, fill=color + (235,))
            sprites.append(tile.resize((30, 30), Image.LANCZOS))
        pieces.append({
            "sprites": sprites, "x": rng.uniform(0, W), "y": rng.random(), "falls": rng.choice([1, 1, 2]),
            "sway": rng.uniform(10, 40), "phase": rng.random(), "turns": rng.choice([2, 3, 4]),
        })
    return pieces


def balloon(color):
    scale = 3
    image = Image.new("RGBA", (110 * scale, 260 * scale), color + (0,))
    draw = ImageDraw.Draw(image)
    draw.line([((55 + 5 * math.sin(i / 12)) * scale, (128 + i) * scale) for i in range(125)], fill=(255, 255, 255, 110), width=4)
    draw.polygon([(p[0] * scale, p[1] * scale) for p in ((55, 122), (46, 137), (64, 137))], fill=color + (235,))
    draw.ellipse((6 * scale, 4 * scale, 104 * scale, 126 * scale), fill=color + (235,))
    shine = Image.new("RGBA", image.size)
    ImageDraw.Draw(shine).ellipse((24 * scale, 20 * scale, 48 * scale, 56 * scale), fill=(255, 255, 255, 130))
    image.alpha_composite(shine.filter(ImageFilter.GaussianBlur(12)))
    return image.resize((110, 260), Image.LANCZOS)


def frames(name, photo_path, age, seed):
    rng = random.Random(seed)
    theme = THEMES[seed % len(THEMES)]
    base, ray_mask, person = background(theme), rays(), portrait(photo_path, name, theme)
    white, gold = text_layers(name, age)
    pieces = confetti(rng, theme[2])
    balloons = [
        (balloon(theme[2][i % 3]), x, i / 6 + rng.uniform(-0.05, 0.05))
        for i, x in enumerate((-25, 635, 35, 575, -45, 655))
    ]
    shimmer = Image.new("L", (260, H))
    shimmer.paste(Image.linear_gradient("L").rotate(90).resize((130, H)), (0, 0))
    shimmer.paste(Image.linear_gradient("L").rotate(-90).resize((130, H)), (130, 0))
    shadow = Image.new("L", (W, H))
    shadow.paste(ImageChops.lighter(white, gold), (0, 3))
    shadow = shadow.filter(ImageFilter.GaussianBlur(5))

    for index in range(FRAMES):
        t = index / FRAMES
        frame = base.copy()
        turned = ray_mask.rotate(30 * t, Image.BILINEAR)
        frame.paste(Image.new("RGB", turned.size, GOLD_LIGHT), (CENTER[0] - 500, CENTER[1] - 500), turned)

        for sprite, x, phase in balloons:
            y = H - ((t + phase) % 1) * (H + 260)
            frame.paste(sprite, (round(x + 12 * math.sin(math.tau * (t * 2 + phase))), round(y)), sprite)

        def draw_pieces(group):
            for p in group:
                y = ((p["y"] + t * p["falls"]) % 1) * (H + 60) - 45
                x = p["x"] + p["sway"] * math.sin(math.tau * (t * 2 + p["phase"]))
                sprite = p["sprites"][int((t * p["turns"] + p["phase"]) * 24) % 24]
                frame.paste(sprite, (round(x), round(y)), sprite)

        draw_pieces(pieces[:60])
        bob = round(5 * math.sin(math.tau * t))
        half = person.width // 2
        frame.paste(person, (CENTER[0] - half, CENTER[1] - half + bob), person)

        # Ramka atrofida yuguradigan uchqunlar
        draw = ImageDraw.Draw(frame)
        for i in range(24):
            a = math.tau * (i + 2 * t) / 24
            r = 2 + 3 * (0.5 + 0.5 * math.sin(math.tau * (2 * t + i / 6)))
            x, y = CENTER[0] + (half + 16) * math.cos(a), CENTER[1] + bob + (half + 16) * math.sin(a)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=GOLD_LIGHT)

        draw_pieces(pieces[60:])
        frame.paste((0, 0, 0), (0, 0), shadow)
        frame.paste((255, 255, 255), (0, 0), white)
        frame.paste(GOLD, (0, 0), gold)
        light = Image.new("L", (W, H))
        light.paste(shimmer, (round(-260 + t * (W + 260)), 0))
        frame.paste((255, 255, 255), (0, 0), ImageChops.multiply(gold, light))
        yield frame


def render_card(name, photo_path=None, age=None, seed=0):
    """MP4 baytlarini qaytaradi. Og'ir ish: asosiy oqimdan tashqarida chaqiring."""
    name = " ".join(name.replace("ʻ", "‘").replace("ʼ", "’").split())
    handle, path = tempfile.mkstemp(suffix=".mp4")
    os.close(handle)
    try:
        writer = imageio_ffmpeg.write_frames(
            path, (W, H), fps=FPS, codec="libx264", quality=None, macro_block_size=2,
            output_params=["-crf", "23", "-preset", "veryfast", "-movflags", "+faststart"],
        )
        writer.send(None)
        try:
            for frame in frames(name, photo_path, age, seed):
                writer.send(frame.tobytes())
        finally:
            writer.close()
        return Path(path).read_bytes()
    finally:
        os.unlink(path)
