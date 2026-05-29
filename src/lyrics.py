"""
Lyrics parsing and synchronization module.
Supports LRC format and simple CSV+timestamp format.
"""

import re
import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass
class LyricLine:
    time: float   # seconds
    text: str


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
    """
    Parse simple CSV with columns: time_seconds, text
    Example row: 12.5, "Hello world"
    """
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
                pass  # Skip header or malformed rows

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
        # Try LRC first, fallback to CSV
        try:
            result = parse_lrc(path)
            if result:
                return result
        except Exception:
            pass
        return parse_csv(path)


def get_active_lyric(lyrics: list[LyricLine], t: float, display_duration: float = 3.5) -> LyricLine | None:
    """Return the lyric line active at time t, or None."""
    active = None
    for line in lyrics:
        if line.time <= t:
            active = line
        elif line.time > t:
            break

    if active is None:
        return None

    # Hide lyric after display_duration seconds (or until next lyric)
    idx = lyrics.index(active)
    if idx + 1 < len(lyrics):
        next_time = lyrics[idx + 1].time
        end_time = min(active.time + display_duration, next_time)
    else:
        end_time = active.time + display_duration

    if t > end_time:
        return None

    return active


def get_lyric_progress(lyrics: list[LyricLine], t: float, display_duration: float = 3.5) -> float:
    """
    Return progress (0.0-1.0) of current lyric line at time t.
    Used for karaoke-style highlight sweep.
    """
    line = get_active_lyric(lyrics, t, display_duration)
    if line is None:
        return 0.0

    idx = lyrics.index(line)
    if idx + 1 < len(lyrics):
        duration = min(display_duration, lyrics[idx + 1].time - line.time)
    else:
        duration = display_duration

    if duration <= 0:
        return 1.0

    return min(1.0, max(0.0, (t - line.time) / duration))
