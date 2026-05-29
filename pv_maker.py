#!/usr/bin/env python3
"""
pv_maker.py — Automatic PV (music video) generator.

Usage:
    python pv_maker.py --audio song.mp3 --images ./images --lyrics song.lrc --output pv.mp4
"""

import argparse
import os
import sys
import glob
import random
import time
from pathlib import Path

import numpy as np
from PIL import Image
from tqdm import tqdm

# ---------------------------------------------------------------------------
# ffmpeg path auto-detection
# ---------------------------------------------------------------------------

def _configure_ffmpeg():
    """Try to locate ffmpeg and tell moviepy/imageio where it is."""
    import shutil
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        os.environ.setdefault("FFMPEG_BINARY", ffmpeg)
        return ffmpeg

    # Common install locations
    candidates = [
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
        "/usr/local/bin/ffmpeg",
        "/opt/homebrew/bin/ffmpeg",
        "/usr/bin/ffmpeg",
    ]
    for c in candidates:
        if Path(c).exists():
            os.environ["FFMPEG_BINARY"] = c
            return c

    print(
        "[warn] ffmpeg not found in PATH. Install ffmpeg and add it to PATH.\n"
        "       See README.md for installation instructions.",
        file=sys.stderr,
    )
    return None


_configure_ffmpeg()

# Import moviepy AFTER setting FFMPEG_BINARY
try:
    from moviepy.editor import AudioFileClip, VideoClip
except ImportError:
    print("[error] moviepy not installed. Run: pip install -r requirements.txt", file=sys.stderr)
    sys.exit(1)

from src.audio_analysis import analyze_audio, get_onset_strength_at, get_scene_change_times
from src.lyrics import load_lyrics, get_active_lyric, get_lyric_progress
from src.effects import (
    apply_ken_burns,
    apply_cinematic_grade,
    apply_beat_flash,
    crossfade,
    render_lyric,
    lyric_fade_alpha,
)


# ---------------------------------------------------------------------------
# Image loading
# ---------------------------------------------------------------------------

def load_images(folder: str) -> list[Image.Image]:
    extensions = ("*.jpg", "*.jpeg", "*.png", "*.JPG", "*.JPEG", "*.PNG")
    paths = []
    for ext in extensions:
        paths.extend(glob.glob(os.path.join(folder, ext)))
    paths = sorted(set(paths))

    if not paths:
        print(f"[error] No images found in: {folder}", file=sys.stderr)
        sys.exit(1)

    print(f"[images] Loaded {len(paths)} image(s) from {folder}")
    images = []
    for p in paths:
        try:
            img = Image.open(p).convert("RGB")
            images.append(img)
        except Exception as e:
            print(f"[warn] Could not load {p}: {e}", file=sys.stderr)

    if not images:
        print("[error] No valid images loaded.", file=sys.stderr)
        sys.exit(1)

    return images


def fit_image(img: Image.Image, target: tuple[int, int]) -> Image.Image:
    """Resize + center-crop image to target (w, h)."""
    tw, th = target
    scale = max(tw / img.width, th / img.height)
    nw, nh = int(img.width * scale), int(img.height * scale)
    img = img.resize((nw, nh), Image.LANCZOS)
    x = (nw - tw) // 2
    y = (nh - th) // 2
    return img.crop((x, y, x + tw, y + th))


# ---------------------------------------------------------------------------
# Scene schedule
# ---------------------------------------------------------------------------

def build_scene_schedule(
    scene_times: list[float],
    images: list[Image.Image],
    duration: float,
) -> list[dict]:
    """Assign images to scene slots with Ken Burns params."""
    scenes = []
    rng = random.Random(42)

    for i, start in enumerate(scene_times):
        end = scene_times[i + 1] if i + 1 < len(scene_times) else duration
        img_idx = i % len(images)
        scenes.append({
            "start": start,
            "end": end,
            "image": images[img_idx],
            "zoom_start": rng.uniform(1.0, 1.03),
            "zoom_end": rng.uniform(1.05, 1.10),
            "pan_x": rng.uniform(-0.3, 0.3),
            "pan_y": rng.uniform(-0.2, 0.2),
        })
    return scenes


def get_current_scene(scenes: list[dict], t: float) -> tuple[dict, int]:
    for i, sc in enumerate(scenes):
        if sc["start"] <= t < sc["end"]:
            return sc, i
    return scenes[-1], len(scenes) - 1


# ---------------------------------------------------------------------------
# Lyric line end-time helper
# ---------------------------------------------------------------------------

def get_lyric_end(lyrics, idx: int, display_duration: float = 3.5) -> float:
    line = lyrics[idx]
    if idx + 1 < len(lyrics):
        return min(line.time + display_duration, lyrics[idx + 1].time)
    return line.time + display_duration


# ---------------------------------------------------------------------------
# Main frame renderer
# ---------------------------------------------------------------------------

class PVRenderer:
    def __init__(
        self,
        images: list[Image.Image],
        scenes: list[dict],
        lyrics,
        analysis,
        resolution: tuple[int, int],
        crossfade_duration: float,
        karaoke: bool,
        font_size: int,
    ):
        self.images = images
        self.scenes = scenes
        self.lyrics = lyrics
        self.analysis = analysis
        self.resolution = resolution
        self.crossfade_duration = crossfade_duration
        self.karaoke = karaoke
        self.font_size = font_size

        # Pre-fit images for speed
        self._fitted: dict[int, Image.Image] = {}

    def _get_fitted(self, img: Image.Image, idx: int) -> Image.Image:
        if idx not in self._fitted:
            self._fitted[idx] = fit_image(img, self.resolution)
        return self._fitted[idx]

    def make_frame(self, t: float) -> np.ndarray:
        scene, scene_idx = get_current_scene(self.scenes, t)
        scene_duration = scene["end"] - scene["start"]
        scene_duration = max(scene_duration, 0.001)
        progress = (t - scene["start"]) / scene_duration
        progress = max(0.0, min(1.0, progress))

        base_img = self._get_fitted(scene["image"], scene_idx % len(self.images))

        # Ken Burns
        frame = apply_ken_burns(
            base_img,
            progress,
            zoom_start=scene["zoom_start"],
            zoom_end=scene["zoom_end"],
            pan_x=scene["pan_x"],
            pan_y=scene["pan_y"],
            target_size=self.resolution,
        )

        # Crossfade with next scene
        time_until_end = scene["end"] - t
        if time_until_end < self.crossfade_duration and scene_idx + 1 < len(self.scenes):
            next_scene = self.scenes[scene_idx + 1]
            next_base = self._get_fitted(next_scene["image"], (scene_idx + 1) % len(self.images))
            alpha = 1.0 - (time_until_end / self.crossfade_duration)
            next_frame = apply_ken_burns(
                next_base,
                0.0,
                zoom_start=next_scene["zoom_start"],
                zoom_end=next_scene["zoom_end"],
                pan_x=next_scene["pan_x"],
                pan_y=next_scene["pan_y"],
                target_size=self.resolution,
            )
            frame = crossfade(frame, next_frame, alpha)

        # Color grading
        frame = apply_cinematic_grade(frame)

        # Beat flash
        onset = get_onset_strength_at(self.analysis, t)
        flash_strength = max(0.0, onset - 0.5) * 2.0  # only on strong beats
        frame = apply_beat_flash(frame, flash_strength * 0.4)

        # Lyric overlay
        if self.lyrics:
            active = get_active_lyric(self.lyrics, t)
            if active:
                idx_l = self.lyrics.index(active)
                line_end = get_lyric_end(self.lyrics, idx_l)
                alpha = lyric_fade_alpha(t, active.time, line_end)
                kprogress = get_lyric_progress(self.lyrics, t) if self.karaoke else 0.0
                frame = render_lyric(
                    frame,
                    active.text,
                    fade_alpha=alpha,
                    karaoke_progress=kprogress,
                    font_size=self.font_size,
                    karaoke=self.karaoke,
                )

        return np.array(frame)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_resolution(s: str) -> tuple[int, int]:
    parts = s.lower().replace("x", "x").split("x")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError(f"Invalid resolution: {s}. Use WxH, e.g. 1920x1080")
    return int(parts[0]), int(parts[1])


def main():
    parser = argparse.ArgumentParser(
        description="PV Maker — generate a music video from audio, images, and lyrics.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--audio", required=True, help="Audio file (.mp3 or .wav)")
    parser.add_argument("--images", required=True, help="Folder containing JPG/PNG images")
    parser.add_argument("--lyrics", default=None, help="Lyrics file (.lrc or .csv). Optional.")
    parser.add_argument("--lyrics-text", default=None,
                        help="Plain text lyrics file (no timestamps). Use with --whisper for auto-sync.")
    parser.add_argument("--whisper", action="store_true",
                        help="Auto-detect lyric timing with Whisper AI (requires --lyrics-text)")
    parser.add_argument("--whisper-model", default="base",
                        choices=["tiny", "base", "small", "medium", "large"],
                        help="Whisper model size (default: base). larger=accurate but slower.")
    parser.add_argument("--whisper-lang", default="ja",
                        help="Language code for Whisper (default: ja). e.g. en, zh, ko")
    parser.add_argument("--save-lrc", default=None,
                        help="Save auto-generated LRC to this path (optional)")
    parser.add_argument("--output", default="output/pv.mp4", help="Output MP4 path (default: output/pv.mp4)")
    parser.add_argument("--fps", type=int, default=30, help="Frame rate (default: 30)")
    parser.add_argument("--resolution", type=parse_resolution, default=(1920, 1080),
                        metavar="WxH", help="Output resolution (default: 1920x1080)")
    parser.add_argument("--transition", choices=["crossfade", "cut"], default="crossfade",
                        help="Scene transition style (default: crossfade)")
    parser.add_argument("--crossfade-duration", type=float, default=0.5,
                        help="Crossfade duration in seconds (default: 0.5)")
    parser.add_argument("--scene-strategy", choices=["downbeat", "beat", "onset"], default="downbeat",
                        help="Scene change timing strategy (default: downbeat)")
    parser.add_argument("--min-scene-duration", type=float, default=3.0,
                        help="Minimum seconds per scene (default: 3.0)")
    parser.add_argument("--font-size", type=int, default=72, help="Lyric font size (default: 72)")
    parser.add_argument("--karaoke", action="store_true", help="Enable karaoke-style lyric highlight")
    parser.add_argument("--no-grade", action="store_true", help="Disable cinematic color grading")
    parser.add_argument("--threads", type=int, default=2, help="moviepy render threads (default: 2)")

    args = parser.parse_args()

    # Validate inputs
    if not Path(args.audio).exists():
        print(f"[error] Audio file not found: {args.audio}", file=sys.stderr)
        sys.exit(1)
    if not Path(args.images).is_dir():
        print(f"[error] Images folder not found: {args.images}", file=sys.stderr)
        sys.exit(1)
    if args.lyrics and not Path(args.lyrics).exists():
        print(f"[error] Lyrics file not found: {args.lyrics}", file=sys.stderr)
        sys.exit(1)
    if args.lyrics_text and not Path(args.lyrics_text).exists():
        print(f"[error] Lyrics text file not found: {args.lyrics_text}", file=sys.stderr)
        sys.exit(1)
    if args.whisper and not args.lyrics_text:
        print("[error] --whisper requires --lyrics-text <path>", file=sys.stderr)
        sys.exit(1)

    # Create output directory
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("  PV Maker")
    print("=" * 60)

    # --- Audio analysis ---
    analysis = analyze_audio(args.audio)

    # --- Load assets ---
    images = load_images(args.images)

    # --- Lyrics: Whisper auto-sync or manual LRC ---
    lyrics = []
    if args.whisper and args.lyrics_text:
        # Auto-sync with Whisper
        from src.whisper_sync import auto_sync_lyrics
        lyrics = auto_sync_lyrics(
            audio_path=args.audio,
            lyrics_txt_path=args.lyrics_text,
            model_size=args.whisper_model,
            language=args.whisper_lang,
            lrc_output_path=args.save_lrc,
        )
        print(f"[lyrics] Auto-synced {len(lyrics)} lines via Whisper.")
    elif args.lyrics_text and not args.whisper:
        print("[warn] --lyrics-text specified without --whisper. Add --whisper to enable auto-sync.")
        print("[lyrics] No lyrics loaded. Use --lyrics for LRC or add --whisper for auto-sync.")
    elif args.lyrics:
        lyrics = load_lyrics(args.lyrics)
        print(f"[lyrics] Loaded {len(lyrics)} lines from {args.lyrics}")
    else:
        print("[lyrics] No lyrics — proceeding without subtitles.")

    # --- Build scene schedule ---
    scene_times = get_scene_change_times(
        analysis,
        strategy=args.scene_strategy,
        min_interval=args.min_scene_duration,
    )
    scenes = build_scene_schedule(scene_times, images, analysis.duration)
    print(f"[scenes] {len(scenes)} scenes scheduled")

    # --- Build renderer ---
    crossfade_dur = args.crossfade_duration if args.transition == "crossfade" else 0.0

    renderer = PVRenderer(
        images=images,
        scenes=scenes,
        lyrics=lyrics,
        analysis=analysis,
        resolution=args.resolution,
        crossfade_duration=crossfade_dur,
        karaoke=args.karaoke,
        font_size=args.font_size,
    )

    # --- Render video ---
    print(f"[render] Resolution: {args.resolution[0]}x{args.resolution[1]}, FPS: {args.fps}")
    print(f"[render] Output: {out_path}")
    print("[render] Starting... (this may take a while)")

    start_time = time.time()

    # Wrap make_frame with tqdm progress
    total_frames = int(analysis.duration * args.fps)
    pbar = tqdm(total=total_frames, unit="frame", desc="Rendering")
    last_frame_count = [0]

    def frame_with_progress(t):
        frame_num = int(t * args.fps)
        delta = frame_num - last_frame_count[0]
        if delta > 0:
            pbar.update(delta)
            last_frame_count[0] = frame_num
        return renderer.make_frame(t)

    video = VideoClip(frame_with_progress, duration=analysis.duration)
    audio = AudioFileClip(args.audio)
    video = video.set_audio(audio)

    video.write_videofile(
        str(out_path),
        fps=args.fps,
        codec="libx264",
        audio_codec="aac",
        threads=args.threads,
        preset="medium",
        ffmpeg_params=["-crf", "18"],
        logger=None,  # suppress moviepy's own progress bar
    )

    pbar.close()
    elapsed = time.time() - start_time
    print(f"\n[done] Rendered in {elapsed:.1f}s → {out_path}")


if __name__ == "__main__":
    main()
