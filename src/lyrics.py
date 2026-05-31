"""
Lyrics parsing and synchronization module.
Supports LRC format and simple CSV+timestamp format.

Fix #1: Lyrics never disappear while singing.
  - Active lyric stays visible until the NEXT lyric begins (no fixed timeout).
  - Only fade out in the final 0.4s before the next line starts.
  - After the last lyric, stay visible for up to 8 seconds.
"""

import re
import csv
from dataclasses import dataclass
from pathlib import Path


# How long the LAST lyric stays visible after it starts (seconds)
LAST_LYRIC_HOLD = 8.0
# Fade-out window before next lyric (seconds)
FADE_OUT_WINDOW = 0.4
# Fade-in window after lyric starts (seconds)
FADE_IN_WINDOW = 0.3


@dataclass
class LyricLine:
    time: float   # seconds
    text: str


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------

def parse_lrc(path: str) -> list[LyricLine]:
    """Parse LRC file format: [mm:ss.xx] or [mm:ss:xx] timestamps."""
    lines = []
    pattern = re.compile(r"\[(\d{1,2}):(\d{2})[\.\:](\d{1,3})\](.*)")

    with open(path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            raw = raw.strip()
            if not raw or raw.startswith("[ti:") or raw.startswith("[ar:") \
               or raw.startswith("[al:") or raw.startswith("[by:") \
               or raw.startswith("[offset:") or raw.startswith("[length:"):
                continue
            m = pattern.match(raw)
            if m:
                minutes = int(m.group(1))
                seconds = int(m.group(2))
                centis_str = m.group(3).ljust(3, "0")[:3]
                millis = int(centis_str)
                time_sec = minutes * 60 + seconds + millis / 1000.0
                text = m.group(4).strip()
                if text:
                    lines.append(LyricLine(time=time_sec, text=text))

    lines.sort(key=lambda x: x.time)
    return lines


def parse_csv(path: str) -> list[LyricLine]:
    """Parse simple CSV: time_seconds, text"""
    lines = []
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) < 2:
                continue
            try:
                t = float(row[0].strip())
                text = row[1].strip()
                if text:
                    lines.append(LyricLine(time=t, text=text))
            except ValueError:
                pass

    lines.sort(key=lambda x: x.time)
    return lines


def load_lyrics(path: str) -> list[LyricLine]:
    """Auto-detect format and load lyrics."""
    ext = Path(path).suffix.lower()
    if ext == ".lrc":
        return parse_lrc(path)
    elif ext == ".csv":
        return parse_csv(path)
    else:
        try:
            result = parse_lrc(path)
            if result:
                return result
        except Exception:
            pass
        return parse_csv(path)


# ---------------------------------------------------------------------------
# #1 Fix: lyrics never disappear while singing
# ---------------------------------------------------------------------------

def _get_line_window(lyrics: list[LyricLine], idx: int) -> tuple[float, float]:
    """
    Return (start, end) time for the lyric at index idx.

    end = next lyric's start time (so lyrics are visible the entire gap).
    For the last lyric, end = start + LAST_LYRIC_HOLD.
    """
    line = lyrics[idx]
    start = line.time
    if idx + 1 < len(lyrics):
        end = lyrics[idx + 1].time   # visible right up until next line
    else:
        end = start + LAST_LYRIC_HOLD
    return start, end


def get_active_lyric(lyrics: list[LyricLine], t: float, **_) -> LyricLine | None:
    """
    Return the lyric line active at time t, or None.

    A lyric is active from its timestamp until the next lyric starts.
    No fixed display_duration — lyrics never cut off mid-sentence.
    """
    if not lyrics:
        return None

    active_idx = -1
    for i, line in enumerate(lyrics):
        if line.time <= t:
            active_idx = i
        else:
            break

    if active_idx < 0:
        return None

    _, end = _get_line_window(lyrics, active_idx)
    if t > end:
        return None

    return lyrics[active_idx]


def lyric_fade_alpha_v2(lyrics: list[LyricLine], t: float) -> float:
    """
    Return display alpha (0.0-1.0) for whichever lyric is active at t.

    - Fade IN over FADE_IN_WINDOW seconds after lyric starts.
    - Stay at 1.0 throughout the middle.
    - Fade OUT over FADE_OUT_WINDOW seconds before next lyric starts
      (only if gap to next lyric is > 0.5s, otherwise instant switch).
    """
    if not lyrics:
        return 0.0

    active_idx = -1
    for i, line in enumerate(lyrics):
        if line.time <= t:
            active_idx = i
        else:
            break

    if active_idx < 0:
        return 0.0

    start, end = _get_line_window(lyrics, active_idx)
    if t > end:
        return 0.0

    # Fade in
    elapsed = t - start
    fade_in = min(1.0, elapsed / FADE_IN_WINDOW)

    # Fade out (only if gap is wide enough)
    gap = end - start
    if gap > FADE_OUT_WINDOW * 2:
        time_left = end - t
        fade_out = min(1.0, time_left / FADE_OUT_WINDOW)
    else:
        fade_out = 1.0  # instant switch — no fade out

    return min(fade_in, fade_out)


def get_lyric_progress(lyrics: list[LyricLine], t: float, **_) -> float:
    """
    Return karaoke progress (0.0-1.0) of current lyric line at time t.
    """
    active = get_active_lyric(lyrics, t)
    if active is None:
        return 0.0

    idx = lyrics.index(active)
    start, end = _get_line_window(lyrics, idx)
    duration = end - start
    if duration <= 0:
        return 1.0
    return min(1.0, max(0.0, (t - start) / duration))
