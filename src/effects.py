"""
Visual effects module.
Ken Burns, crossfade, beat flash, color grading, lyric overlay.
"""

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
from pathlib import Path
import sys


# ---------------------------------------------------------------------------
# Font helpers
# ---------------------------------------------------------------------------

_FONT_CACHE: dict[int, ImageFont.FreeTypeFont] = {}

NOTO_CANDIDATES = [
    # Linux
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    # macOS
    "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
    "/Library/Fonts/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/Supplemental/NotoSans-Regular.ttf",
    # Windows
    "C:/Windows/Fonts/msgothic.ttc",
    "C:/Windows/Fonts/meiryo.ttc",
    "C:/Windows/Fonts/YuGothM.ttc",
    "C:/Windows/Fonts/NotoSans-Regular.ttf",
]


def _find_font(size: int) -> ImageFont.FreeTypeFont:
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]

    for path in NOTO_CANDIDATES:
        if Path(path).exists():
            try:
                font = ImageFont.truetype(path, size)
                _FONT_CACHE[size] = font
                return font
            except Exception:
                continue

    # Last resort: Pillow default
    font = ImageFont.load_default()
    _FONT_CACHE[size] = font
    return font


# ---------------------------------------------------------------------------
# Ken Burns effect
# ---------------------------------------------------------------------------

def apply_ken_burns(
    img: Image.Image,
    progress: float,           # 0.0 → 1.0 within this scene
    zoom_start: float = 1.0,
    zoom_end: float = 1.08,
    pan_x: float = 0.0,        # -1.0 (left) to 1.0 (right)
    pan_y: float = 0.0,
    target_size: tuple[int, int] = (1920, 1080),
) -> Image.Image:
    """Apply Ken Burns (slow zoom + pan) to image."""
    w, h = target_size
    zoom = zoom_start + (zoom_end - zoom_start) * progress

    # Compute crop size (smaller → zoomed in more)
    crop_w = int(w / zoom)
    crop_h = int(h / zoom)

    # Resize source to at least target size * zoom_end
    src = img.copy()
    scale = max(w * zoom_end / src.width, h * zoom_end / src.height)
    new_w = int(src.width * scale)
    new_h = int(src.height * scale)
    src = src.resize((new_w, new_h), Image.LANCZOS)

    # Pan offset (normalized -0.5 to 0.5 of available space)
    max_dx = (src.width - crop_w)
    max_dy = (src.height - crop_h)
    cx = int(max_dx * (0.5 + pan_x * 0.5 * progress))
    cy = int(max_dy * (0.5 + pan_y * 0.5 * progress))

    cx = max(0, min(cx, src.width - crop_w))
    cy = max(0, min(cy, src.height - crop_h))

    cropped = src.crop((cx, cy, cx + crop_w, cy + crop_h))
    return cropped.resize(target_size, Image.LANCZOS)


# ---------------------------------------------------------------------------
# Color grading
# ---------------------------------------------------------------------------

def apply_cinematic_grade(img: Image.Image, strength: float = 0.6) -> Image.Image:
    """Apply a cinematic teal-orange color grade with slight vignette."""
    arr = np.array(img, dtype=np.float32)

    # Teal shadows, warm highlights
    lum = arr.mean(axis=2, keepdims=True) / 255.0
    shadow_mask = (1.0 - lum) * strength
    highlight_mask = lum * strength * 0.5

    arr[:, :, 0] += highlight_mask[:, :, 0] * 20   # Red +  (warm highlights)
    arr[:, :, 1] -= shadow_mask[:, :, 0] * 8        # Green - (teal shadows)
    arr[:, :, 2] += shadow_mask[:, :, 0] * 15       # Blue +  (teal shadows)

    arr = np.clip(arr, 0, 255).astype(np.uint8)
    result = Image.fromarray(arr)

    # Slight contrast boost
    result = ImageEnhance.Contrast(result).enhance(1.1)
    result = ImageEnhance.Color(result).enhance(1.05)

    # Vignette
    result = _add_vignette(result, strength=0.35)
    return result


def _add_vignette(img: Image.Image, strength: float = 0.4) -> Image.Image:
    w, h = img.size
    X, Y = np.meshgrid(np.linspace(-1, 1, w), np.linspace(-1, 1, h))
    radius = np.sqrt(X**2 + Y**2)
    vignette = 1.0 - np.clip(radius * strength, 0, 1)
    vignette = vignette[:, :, np.newaxis]

    arr = np.array(img, dtype=np.float32)
    arr = arr * vignette
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


# ---------------------------------------------------------------------------
# Beat flash
# ---------------------------------------------------------------------------

def apply_beat_flash(img: Image.Image, strength: float) -> Image.Image:
    """Brighten image slightly on beats. strength 0-1."""
    if strength < 0.01:
        return img
    factor = 1.0 + strength * 0.25
    return ImageEnhance.Brightness(img).enhance(factor)


# ---------------------------------------------------------------------------
# Crossfade
# ---------------------------------------------------------------------------

def crossfade(img_a: Image.Image, img_b: Image.Image, alpha: float) -> Image.Image:
    """Linear crossfade between two images. alpha 0=a, 1=b."""
    if img_a.size != img_b.size:
        img_b = img_b.resize(img_a.size, Image.LANCZOS)
    return Image.blend(img_a, img_b, alpha)


# ---------------------------------------------------------------------------
# Lyric overlay
# ---------------------------------------------------------------------------

def render_lyric(
    img: Image.Image,
    text: str,
    fade_alpha: float = 1.0,       # 0-1 for fade in/out
    karaoke_progress: float = 0.0, # 0-1 for karaoke sweep
    font_size: int = 72,
    karaoke: bool = False,
) -> Image.Image:
    """Draw lyric text onto image with semi-transparent black bar (#7), shadow, fade, and optional karaoke highlight."""
    if not text or fade_alpha <= 0:
        return img

    draw_img = img.copy().convert("RGBA")
    overlay = Image.new("RGBA", draw_img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font = _find_font(font_size)
    W, H = draw_img.size

    # Measure text
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = (W - tw) // 2
    y = H - th - 80

    alpha_int = int(fade_alpha * 255)

    # --- #7 Fix: semi-transparent black bar behind lyrics ---
    bar_padding_x = 40
    bar_padding_y = 18
    bar_x0 = x - bar_padding_x
    bar_y0 = y - bar_padding_y
    bar_x1 = x + tw + bar_padding_x
    bar_y1 = y + th + bar_padding_y
    bar_alpha = int(fade_alpha * 175)  # 0-255, ~70% opacity
    draw.rounded_rectangle(
        [bar_x0, bar_y0, bar_x1, bar_y1],
        radius=12,
        fill=(0, 0, 0, bar_alpha),
    )

    # Drop shadow (lighter now that we have the bar)
    shadow_alpha = int(alpha_int * 0.5)
    for dx, dy in [(2, 2), (3, 3)]:
        draw.text((x + dx, y + dy), text, font=font, fill=(0, 0, 0, shadow_alpha))

    if karaoke and karaoke_progress > 0:
        # Base text (white)
        draw.text((x, y), text, font=font, fill=(255, 255, 255, alpha_int))

        # Highlight sweep (gold/yellow) using clip mask
        clip_w = int(tw * karaoke_progress)
        if clip_w > 0:
            highlight_layer = Image.new("RGBA", draw_img.size, (0, 0, 0, 0))
            hdraw = ImageDraw.Draw(highlight_layer)
            hdraw.text((x, y), text, font=font, fill=(255, 230, 50, alpha_int))
            # Mask to clip_w
            mask = Image.new("L", draw_img.size, 0)
            mask_draw = ImageDraw.Draw(mask)
            mask_draw.rectangle([x, y, x + clip_w, y + th + 10], fill=255)
            highlight_layer.putalpha(
                Image.fromarray(
                    np.minimum(
                        np.array(highlight_layer.split()[3]),
                        np.array(mask)
                    )
                )
            )
            overlay = Image.alpha_composite(overlay, highlight_layer)
    else:
        draw.text((x, y), text, font=font, fill=(255, 255, 255, alpha_int))

    result = Image.alpha_composite(draw_img, overlay)
    return result.convert("RGB")


# ---------------------------------------------------------------------------
# Lyric fade helpers
# ---------------------------------------------------------------------------

def lyric_fade_alpha(
    t: float,
    line_start: float,
    line_end: float,
    fade_duration: float = 0.4,
) -> float:
    """Return alpha (0-1) for lyric at time t, with smooth fade in/out."""
    if t < line_start or t > line_end:
        return 0.0
    fade_in = min(1.0, (t - line_start) / fade_duration)
    fade_out = min(1.0, (line_end - t) / fade_duration)
    return min(fade_in, fade_out)
