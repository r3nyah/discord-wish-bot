from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from config import WRAPPED_GIF_FILE

SIZE = (1080, 1080)
BG_TOP = (15, 18, 38)
BG_BOTTOM = (28, 22, 62)
CARD_BG = (30, 34, 68)
ACCENT_GOLD = (255, 209, 102)
ACCENT_CYAN = (72, 202, 228)
ACCENT_PINK = (247, 118, 142)
ACCENT_MINT = (115, 218, 202)
TEXT_PRIMARY = (245, 247, 255)
TEXT_MUTED = (165, 173, 206)

_FONT_CANDIDATES_BOLD = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "DejaVuSans-Bold.ttf",
]
_FONT_CANDIDATES_REGULAR = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "DejaVuSans.ttf",
]


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = _FONT_CANDIDATES_BOLD if bold else _FONT_CANDIDATES_REGULAR
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _truncate(text: str, max_len: int) -> str:
    return text if len(text) <= max_len else text[: max_len - 1] + "…"


def _make_base(seed: int = 2026) -> Image.Image:
    w, h = SIZE
    y_grad = np.linspace(0, 1, h)[:, None]
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for c in range(3):
        arr[:, :, c] = (BG_TOP[c] * (1 - y_grad) + BG_BOTTOM[c] * y_grad).astype(np.uint8)

    img = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(img)

    rng = random.Random(seed)
    colors = [ACCENT_GOLD, ACCENT_CYAN, ACCENT_PINK, ACCENT_MINT, (255, 255, 255)]
    for _ in range(55):
        x = rng.randint(20, w - 20)
        y = rng.randint(20, h - 20)
        r = rng.randint(2, 5)
        color = rng.choice(colors)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=color)

    # Top accent bar
    draw.rectangle((0, 0, w, 10), fill=ACCENT_GOLD)
    return img


def _draw_header(draw: ImageDraw.ImageDraw, eyebrow: str, title: str, accent: tuple[int, int, int]) -> None:
    f_eyebrow = _load_font(28, bold=True)
    f_title = _load_font(56, bold=True)
    draw.text((80, 76), eyebrow.upper(), font=f_eyebrow, fill=accent)
    draw.text((80, 122), title, font=f_title, fill=TEXT_PRIMARY)


def _draw_footer(draw: ImageDraw.ImageDraw, label: str, page: int, total: int) -> None:
    f_footer = _load_font(24)
    draw.text((80, 1004), label, font=f_footer, fill=TEXT_MUTED)
    page_text = f"{page} / {total}"
    bbox = draw.textbbox((0, 0), page_text, font=f_footer)
    pw = bbox[2] - bbox[0]
    draw.text((1000 - pw, 1004), page_text, font=f_footer, fill=TEXT_MUTED)


def _draw_ranking_bars(
    draw: ImageDraw.ImageDraw,
    items: list[tuple[str, float, str]],
    accent: tuple[int, int, int],
    y_start: int = 260,
) -> None:
    if not items:
        f_empty = _load_font(34)
        draw.text((80, y_start + 40), "No data available for this category.", font=f_empty, fill=TEXT_MUTED)
        return

    f_rank = _load_font(34, bold=True)
    f_name = _load_font(34, bold=True)
    f_val = _load_font(28)

    max_val = max(v for _, v, _ in items) or 1.0
    bar_max_w = 820
    row_h = 132

    for idx, (label, value, value_text) in enumerate(items[:5]):
        y = y_start + idx * row_h
        draw.rounded_rectangle((70, y, 1010, y + 108), radius=20, fill=CARD_BG)
        draw.text((98, y + 18), f"#{idx + 1}", font=f_rank, fill=accent)
        draw.text((170, y + 16), _truncate(label, 24), font=f_name, fill=TEXT_PRIMARY)

        bbox = draw.textbbox((0, 0), value_text, font=f_val)
        vw = bbox[2] - bbox[0]
        draw.text((980 - vw, y + 20), value_text, font=f_val, fill=ACCENT_GOLD)

        # Progress bar
        bar_x = 170
        bar_y = y + 72
        draw.rounded_rectangle((bar_x, bar_y, bar_x + bar_max_w, bar_y + 18), radius=9, fill=(48, 54, 96))
        fill_w = max(24, int(bar_max_w * (value / max_val)))
        draw.rounded_rectangle((bar_x, bar_y, bar_x + fill_w, bar_y + 18), radius=9, fill=accent)


def _render_cover_slide(server_name: str, year: str, summary: dict[str, Any], total_pages: int) -> Image.Image:
    img = _make_base(seed=101)
    draw = ImageDraw.Draw(img)

    f_tag = _load_font(32, bold=True)
    f_big = _load_font(86, bold=True)
    f_sub = _load_font(42)
    f_stat = _load_font(32, bold=True)

    draw.rounded_rectangle((80, 220, 440, 286), radius=33, fill=ACCENT_GOLD)
    draw.text((112, 234), "SERVER WRAPPED", font=f_tag, fill=BG_TOP)

    draw.text((80, 326), f"{year}", font=f_big, fill=TEXT_PRIMARY)
    draw.text((80, 434), _truncate(server_name, 26), font=f_sub, fill=ACCENT_CYAN)

    draw.rounded_rectangle((80, 560, 1000, 810), radius=28, fill=CARD_BG)
    draw.text((120, 606), f"Total Log Events", font=f_stat, fill=TEXT_MUTED)
    draw.text((120, 650), f"{summary.get('total_events', 0):,}", font=f_big, fill=ACCENT_GOLD)

    draw.text((580, 606), "Unique Members", font=f_stat, fill=TEXT_MUTED)
    draw.text((580, 650), f"{summary.get('total_users', 0):,}", font=f_big, fill=ACCENT_MINT)

    _draw_footer(draw, "New Year Wish Bot • Powered by Log Analytics", 1, total_pages)
    return img


def _render_summary_slide(summary: dict[str, Any], top_emojis: list[dict[str, Any]], page: int, total_pages: int) -> Image.Image:
    img = _make_base(seed=505)
    draw = ImageDraw.Draw(img)
    _draw_header(draw, "Server Snapshot", "Year in Numbers", ACCENT_PINK)

    stats = [
        ("Deleted Messages", f"{summary.get('total_deleted_messages', 0):,}", ACCENT_PINK),
        ("Edited Messages", f"{summary.get('total_edited_messages', 0):,}", ACCENT_CYAN),
        ("Voice Time", f"{summary.get('total_voice_minutes', 0):.0f} min", ACCENT_MINT),
        ("Members Joined", f"{summary.get('member_joins', 0):,}", ACCENT_GOLD),
    ]

    f_label = _load_font(28)
    f_num = _load_font(54, bold=True)

    positions = [(80, 270), (560, 270), (80, 520), (560, 520)]
    for (label, value, color), (x, y) in zip(stats, positions):
        draw.rounded_rectangle((x, y, x + 440, y + 210), radius=24, fill=CARD_BG)
        draw.text((x + 36, y + 40), label, font=f_label, fill=TEXT_MUTED)
        draw.text((x + 36, y + 98), value, font=f_num, fill=color)

    if top_emojis:
        emoji_str = "   ".join(f"{e['emoji']} ({e['count']})" for e in top_emojis[:4])
        draw.rounded_rectangle((80, 775, 1000, 915), radius=24, fill=CARD_BG)
        draw.text((116, 800), "Top Logged Emojis", font=f_label, fill=TEXT_MUTED)
        draw.text((116, 845), _truncate(emoji_str, 46), font=_load_font(32, bold=True), fill=ACCENT_GOLD)

    _draw_footer(draw, "Server Wrapped", page, total_pages)
    return img


def _render_outro_slide(server_name: str, next_year: str, total_pages: int) -> Image.Image:
    img = _make_base(seed=909)
    draw = ImageDraw.Draw(img)

    f_big = _load_font(74, bold=True)
    f_sub = _load_font(40, bold=True)
    f_body = _load_font(32)

    draw.text((80, 320), "Happy New Year", font=f_big, fill=ACCENT_GOLD)
    draw.text((80, 412), f"{next_year}! ✨", font=f_big, fill=TEXT_PRIMARY)
    draw.text((80, 540), "Thank you for being part of", font=f_body, fill=TEXT_MUTED)
    draw.text((80, 590), _truncate(server_name, 30), font=f_sub, fill=ACCENT_CYAN)
    draw.text((80, 690), "Wishing you more great stories\nand unforgettable moments ahead.", font=f_body, fill=TEXT_PRIMARY)

    _draw_footer(draw, "New Year Wish Bot", total_pages, total_pages)
    return img


def generate_wrapped_gif(
    stats: dict[str, Any],
    *,
    server_name: str = "Our Discord Server",
    year: str = "2026",
    user_names: dict[str, str] | None = None,
    channel_names: dict[str, str] | None = None,
    output_path: Path | None = None,
    frame_duration_ms: int = 3500,
) -> Path:
    """Render Wrapped stat slides with Pillow and combine them into an animated GIF."""
    user_names = user_names or {}
    channel_names = channel_names or {}
    out_file = output_path or WRAPPED_GIF_FILE
    out_file.parent.mkdir(parents=True, exist_ok=True)

    summary = stats.get("summary", {})
    users: list[dict[str, Any]] = stats.get("users", [])
    top_channels: list[dict[str, Any]] = stats.get("top_channels", [])
    top_emojis: list[dict[str, Any]] = stats.get("top_emojis", [])

    try:
        next_year = str(int(year) + 1)
    except ValueError:
        next_year = "New Year"

    def resolve_user(uid: str) -> str:
        return user_names.get(uid, f"User {uid[-4:]}")

    def resolve_channel(ref: str) -> str:
        name = channel_names.get(ref, ref)
        return name if name.startswith("#") else f"#{name}"

    top_chatters = [
        (resolve_user(u["user_id"]), float(u["total_messages"]), f"{u['total_messages']:,} logs")
        for u in sorted(users, key=lambda x: x["total_messages"], reverse=True)[:5]
        if u["total_messages"] > 0
    ]
    top_voice = [
        (resolve_user(u["user_id"]), float(u["total_voice_minutes"]), f"{u['total_voice_minutes']:.0f} min")
        for u in sorted(users, key=lambda x: x["total_voice_minutes"], reverse=True)[:5]
        if u["total_voice_minutes"] > 0
    ]
    top_ch_items = [
        (resolve_channel(c["channel_ref"]), float(c["count"]), f"{c['count']:,} events")
        for c in top_channels[:5]
    ]

    slides: list[Image.Image] = []
    total_pages = 5 + (1 if top_voice else 0)
    page = 1

    slides.append(_render_cover_slide(server_name, year, summary, total_pages))
    page += 1

    # Slide 2: Top Active Members
    s_chat = _make_base(seed=202)
    d = ImageDraw.Draw(s_chat)
    _draw_header(d, "Leaderboard", "Top Active Members", ACCENT_CYAN)
    _draw_ranking_bars(d, top_chatters, ACCENT_CYAN)
    _draw_footer(d, "Server Wrapped", page, total_pages)
    slides.append(s_chat)
    page += 1

    # Slide 3 (optional): Voice King & Queen
    if top_voice:
        s_voice = _make_base(seed=303)
        d = ImageDraw.Draw(s_voice)
        _draw_header(d, "Voice Activity", "Voice King & Queen", ACCENT_MINT)
        _draw_ranking_bars(d, top_voice, ACCENT_MINT)
        _draw_footer(d, "Server Wrapped", page, total_pages)
        slides.append(s_voice)
        page += 1

    # Slide: Most Active Channels
    s_ch = _make_base(seed=404)
    d = ImageDraw.Draw(s_ch)
    _draw_header(d, "Hotspots", "Most Active Channels", ACCENT_GOLD)
    _draw_ranking_bars(d, top_ch_items, ACCENT_GOLD)
    _draw_footer(d, "Server Wrapped", page, total_pages)
    slides.append(s_ch)
    page += 1

    # Slide: Server Snapshot
    slides.append(_render_summary_slide(summary, top_emojis, page, total_pages))
    page += 1

    # Slide: Outro
    slides.append(_render_outro_slide(server_name, next_year, total_pages))

    # Save directly via Pillow so frame duration is reliably in milliseconds.
    gif_frames = [slide.convert("P", palette=Image.Palette.ADAPTIVE, colors=256) for slide in slides]
    gif_frames[0].save(
        out_file,
        format="GIF",
        save_all=True,
        append_images=gif_frames[1:],
        duration=int(frame_duration_ms),
        loop=0,
        optimize=True,
    )
    return out_file
