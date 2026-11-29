"""
Генератор обложек книг на Pillow: минималистичная геометрия в пастельной «книжной» палитре.

Модуль не зависит от Django: ему нужны только название, автор и число-«зерно» (seed).
Один и тот же seed всегда даёт ту же картинку, поэтому повторный запуск seed_demo не меняет файлы.

    image = generate_cover("Путь Абая", "Мухтар Ауэзов", seed=1, label="Классика")
    save_cover(image, Path("media/covers/9780000000001.png"))

Шрифт Lora (SIL OFL 1.1) лежит в apps/books/assets/fonts/ и содержит кириллицу и казахские буквы (Ә, Ғ, Қ, Ң, Ө, Ұ, Ү, Һ, І).
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

COVER_SIZE = (600, 900)  # ширина × высота в пикселях
SUPERSAMPLING = 2  # рисуем в двойном размере и уменьшаем: края фигур и букв получаются гладкими

FONTS_DIR = Path(__file__).resolve().parent / "assets" / "fonts"
FONT_REGULAR = FONTS_DIR / "Lora-Variable.ttf"
FONT_ITALIC = FONTS_DIR / "Lora-Italic-Variable.ttf"

# Поля макета (в пикселях итоговой обложки)
MARGIN = 36
WINDOW_BOX = (MARGIN, MARGIN, COVER_SIZE[0] - MARGIN, 540)  # «окно» с графикой
TEXT_LEFT = MARGIN
TEXT_WIDTH = COVER_SIZE[0] - 2 * MARGIN


@dataclass(frozen=True)
class Palette:
    """Цвета одной обложки: фон, окно с графикой, три тона фигур, цвет текста и приглушённый цвет подписей."""

    name: str
    bg: str
    window: str
    tone1: str
    tone2: str
    tone3: str
    ink: str
    muted: str


PALETTES = (
    Palette("lavender", bg="#ECE6F8", window="#D7CCF0", tone1="#BBA9E6", tone2="#9984D6", tone3="#6E58B8",
            ink="#241B4D", muted="#5A4B93"),
    Palette("mint", bg="#E4F4EC", window="#C7E8D8", tone1="#9DD6BE", tone2="#6FBC9C", tone3="#3F9576",
            ink="#12372A", muted="#2C6650"),
    Palette("sand", bg="#F6EDDC", window="#EBD9B4", tone1="#DDBE86", tone2="#C99F5C", tone3="#A97B3A",
            ink="#3E2F17", muted="#79592A"),
    Palette("indigo", bg="#1F2056", window="#2E3074", tone1="#4548A3", tone2="#6C6FCC", tone3="#A3A6EC",
            ink="#F2F0FF", muted="#BDBFF2"),
    Palette("terracotta", bg="#F7DFD3", window="#F0C4B1", tone1="#E6A38A", tone2="#D8805F", tone3="#BC5A3E",
            ink="#51200F", muted="#8A412B"),
)


def _rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def contrast_ratio(foreground: str, background: str) -> float:
    """Коэффициент контрастности WCAG 2.x (≥ 4.5 — читаемый обычный текст)."""

    def luminance(color: str) -> float:
        channels = []
        for value in _rgb(color):
            value /= 255
            channels.append(value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4)
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

    lighter, darker = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


# --- Композиции --------------------------------------------------------------------------------
# Каждая функция рисует в «окне»: ImageDraw в режиме RGBA, размеры окна (w, h) уже умножены на SUPERSAMPLING.


def _circle(cx: float, cy: float, r: float) -> tuple[float, float, float, float]:
    return cx - r, cy - r, cx + r, cy + r


def _sun_and_hills(d, w, h, pal, rng):
    d.ellipse(_circle(w * rng.uniform(0.3, 0.7), h * rng.uniform(0.24, 0.36), w * rng.uniform(0.15, 0.22)), fill=pal.tone3)
    for step, color in enumerate((pal.tone1, pal.tone2, pal.tone3)):
        base = h * (0.62 + step * 0.13)
        radius_x, radius_y = w * rng.uniform(0.55, 0.8), h * rng.uniform(0.26, 0.38)
        center_x = w * rng.uniform(0.1, 0.9)
        d.ellipse((center_x - radius_x, base - radius_y, center_x + radius_x, base + radius_y), fill=color)


def _arches(d, w, h, pal, rng):
    center = w * rng.uniform(0.45, 0.55)
    colors = [pal.tone3, pal.tone2, pal.tone1, pal.bg]
    width = w * rng.uniform(0.82, 0.92)
    for color in colors:
        d.rounded_rectangle(
            (center - width / 2, h - width * 1.05, center + width / 2, h + 4),
            radius=width / 2, fill=color, corners=(True, True, False, False),
        )
        width *= 0.66
    d.ellipse(_circle(w * rng.choice((0.17, 0.83)), h * 0.16, w * 0.07), fill=pal.tone3)


def _diagonal_bands(d, w, h, pal, rng):
    count, slope = rng.choice((5, 6)), rng.uniform(0.35, 0.6)
    band = (w + h * slope) / count
    colors = (pal.tone1, pal.tone2, pal.tone3)
    for index in range(count):
        left = index * band
        d.polygon(
            [(left, 0), (left + band * 0.7, 0), (left + band * 0.7 - h * slope, h), (left - h * slope, h)],
            fill=colors[index % 3],
        )
    d.ellipse(_circle(w * rng.uniform(0.35, 0.65), h * rng.uniform(0.35, 0.5), w * 0.2), fill=pal.bg)
    d.ellipse(_circle(w * 0.5, h * 0.42, w * 0.08), fill=pal.tone3)


def _dot_grid(d, w, h, pal, rng):
    side = w * rng.uniform(0.5, 0.6)
    d.rounded_rectangle((w - side - w * 0.08, h - side - h * 0.08, w - w * 0.08, h - h * 0.08), radius=w * 0.04, fill=pal.tone3)
    cols, rows = 5, 6
    for col in range(cols):
        for row in range(rows):
            x, y = w * (0.12 + col * 0.1), h * (0.1 + row * 0.095)
            d.ellipse(_circle(x, y, w * 0.026), fill=pal.tone2)
    d.ellipse(_circle(w * 0.3, h * 0.68, w * 0.13), fill=pal.tone1)


def _overlapping_circles(d, w, h, pal, rng):
    radius = w * rng.uniform(0.25, 0.31)
    cx, cy = w * 0.5, h * 0.48
    spread = radius * 0.62
    for index, color in enumerate((pal.tone1, pal.tone2, pal.tone3)):
        angle = math.radians(rng.uniform(0, 60) + index * 120 - 90)
        r, g, b = _rgb(color)
        d.ellipse(_circle(cx + spread * math.cos(angle), cy + spread * math.sin(angle), radius), fill=(r, g, b, 200))


def _mountains(d, w, h, pal, rng):
    d.ellipse(_circle(w * rng.uniform(0.2, 0.8), h * rng.uniform(0.2, 0.3), w * 0.11), fill=pal.tone3)
    for index, color in enumerate((pal.tone1, pal.tone2, pal.tone3)):
        peak_x = w * rng.uniform(0.2, 0.8)
        peak_y = h * (0.28 + index * 0.17 + rng.uniform(-0.03, 0.03))
        half = w * rng.uniform(0.38, 0.55)
        d.polygon([(peak_x - half, h), (peak_x, peak_y), (peak_x + half, h)], fill=color)


def _rings(d, w, h, pal, rng):
    cx, cy = w * rng.uniform(0.42, 0.58), h * rng.uniform(0.44, 0.56)
    for index, color in enumerate((pal.tone1, pal.tone2, pal.tone3, pal.tone2)):
        r = w * (0.46 - index * 0.1)
        d.ellipse(_circle(cx, cy, r), outline=color, width=int(w * 0.035))
    d.ellipse(_circle(cx, cy, w * 0.07), fill=pal.tone3)


COMPOSITIONS = (
    _sun_and_hills, _arches, _diagonal_bands, _dot_grid, _overlapping_circles, _mountains, _rings,
)


def palette_for(seed: int) -> Palette:
    return PALETTES[seed % len(PALETTES)]


def composition_for(seed: int):
    return COMPOSITIONS[(seed + seed // len(PALETTES)) % len(COMPOSITIONS)]


# --- Типографика -------------------------------------------------------------------------------


@lru_cache(maxsize=64)
def _font(path: str, size: int, weight: int) -> ImageFont.FreeTypeFont:
    """Lora — вариативный шрифт: ось Weight 400–700. Если ось недоступна, остаётся обычное начертание."""
    try:
        font = ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default(size)  # шрифт не найден: обложка всё равно создаётся, но без кириллицы
    try:
        font.set_variation_by_axes([weight])
    except (OSError, AttributeError):
        pass
    return font


def _wrap(text: str, font, max_width: float) -> list[str] | None:
    """Переносит по словам; None, если слово шире строки (нужен меньший кегль)."""
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if font.getlength(candidate) <= max_width:
            current = candidate
        elif current and font.getlength(word) <= max_width:
            lines.append(current)
            current = word
        else:
            return None
    if current:
        lines.append(current)
    return lines


def _fit_title(title: str, max_width: float, max_height: float, scale: int):
    """Подбирает самый крупный кегль (≤ 4 строк), при котором заголовок помещается в блок."""
    for size in range(56, 25, -2):
        font = _font(str(FONT_REGULAR), size * scale, 700)
        lines = _wrap(title, font, max_width)
        if lines and len(lines) <= 4 and len(lines) * size * 1.18 * scale <= max_height:
            return font, lines, size
    font = _font(str(FONT_REGULAR), 26 * scale, 700)  # запасной вариант для очень длинных названий
    lines, current = [], ""
    for word in title.split():
        candidate = f"{current} {word}".strip()
        if font.getlength(candidate) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    lines.append(current)
    return font, lines[:5], 26


def _draw_tracked(draw, xy, text, font, fill, tracking):
    """Текст с увеличенным межбуквенным интервалом (для строчки жанра)."""
    x, y = xy
    for char in text:
        draw.text((x, y), char, font=font, fill=fill, anchor="ls")
        x += font.getlength(char) + tracking


# --- Публичный API -----------------------------------------------------------------------------


def generate_cover(title: str, author: str, *, seed: int = 0, label: str = "") -> Image.Image:
    """
    Возвращает RGB-картинку 600×900: окно с геометрической композицией, внизу — метка жанра, название и автор.
    seed определяет палитру, композицию и мелкие отклонения; одинаковый seed — одинаковая картинка.
    """
    scale = SUPERSAMPLING
    width, height = COVER_SIZE[0] * scale, COVER_SIZE[1] * scale
    pal = palette_for(seed)
    rng = random.Random(f"cover-{seed}")

    canvas = Image.new("RGB", (width, height), _rgb(pal.bg))

    # Окно с графикой: рисуем на отдельном слое и вставляем через маску со скруглёнными углами
    left, top, right, bottom = (value * scale for value in WINDOW_BOX)
    window_w, window_h = right - left, bottom - top
    layer = Image.new("RGB", (window_w, window_h), _rgb(pal.window))
    composition_draw = ImageDraw.Draw(layer, "RGBA")
    composition_for(seed)(composition_draw, window_w, window_h, pal, rng)
    mask = Image.new("L", (window_w, window_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, window_w - 1, window_h - 1), radius=22 * scale, fill=255)
    canvas.paste(layer, (left, top), mask)

    # Текст
    draw = ImageDraw.Draw(canvas)
    text_x, text_width = TEXT_LEFT * scale, TEXT_WIDTH * scale
    draw.rectangle((text_x, 572 * scale, text_x + 56 * scale, 574 * scale), fill=_rgb(pal.muted))

    if label:
        _draw_tracked(draw, (text_x, 604 * scale), label.upper(), _font(str(FONT_REGULAR), 15 * scale, 700),
                      _rgb(pal.muted), tracking=2.4 * scale)

    title_top, title_bottom = 612, 810
    font, lines, size = _fit_title(title, text_width, (title_bottom - title_top) * scale, scale)
    line_height = size * 1.18 * scale
    baseline = title_top * scale + size * scale  # первая строка: верх блока + кегль
    for line in lines:
        draw.text((text_x, baseline), line, font=font, fill=_rgb(pal.ink), anchor="ls")
        baseline += line_height

    author_size = 25
    author_font = _font(str(FONT_ITALIC), author_size * scale, 500)
    while author_size > 16 and author_font.getlength(author) > text_width:
        author_size -= 1
        author_font = _font(str(FONT_ITALIC), author_size * scale, 500)
    draw.text((text_x, 856 * scale), author, font=author_font, fill=_rgb(pal.muted), anchor="ls")

    return canvas.resize(COVER_SIZE, Image.LANCZOS)


def save_cover(image: Image.Image, path: Path) -> Path:
    """Сохраняет обложку в PNG (создаёт папку, если её нет)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", optimize=True)
    return path


def cover_relative_name(isbn: str) -> str:
    """Имя файла относительно MEDIA_ROOT: covers/<isbn>.png (то, что хранится в Book.cover)."""
    return f"covers/{isbn}.png"
