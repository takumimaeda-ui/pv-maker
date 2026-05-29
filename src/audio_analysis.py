"""
Audio analysis module using librosa.
Detects beats, tempo, and onset strength for video synchronization.
"""

import numpy as np
import librosa
from dataclasses import dataclass
from typing import Optional


@dataclass
class AudioAnalysis:
    duration: float
    tempo: float
    beat_times: np.ndarray
    downbeat_times: np.ndarray
    onset_strength: np.ndarray
    onset_times: np.ndarray
    sample_rate: int


def analyze_audio(audio_path: str, verbose: bool = True) -> AudioAnalysis:
    """Load and analyze audio file, returning beat/onset data."""
    if verbose:
        print(f"[audio] Loading: {audio_path}")

    y, sr = librosa.load(audio_path, sr=None, mono=True)
    duration = librosa.get_duration(y=y, sr=sr)

    if verbose:
        print(f"[audio] Duration: {duration:.1f}s, Sample rate: {sr}Hz")

    tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr, units="frames")
    beat_times = librosa.frames_to_time(beat_frames, sr=sr)

    # Downbeats: every 4th beat
    downbeat_times = beat_times[::4] if len(beat_times) >= 4 else beat_times

    onset_env = librosa.onset.onset_strength(y=y, sr=sr)
    onset_frames = librosa.onset.onset_detect(onset_envelope=onset_env, sr=sr)
    onset_times = librosa.frames_to_time(onset_frames, sr=sr)

    # Normalize onset strength to [0, 1]
    if onset_env.max() > 0:
        onset_env = onset_env / onset_env.max()

    hop_length = 512
    onset_frame_times = librosa.frames_to_time(
        np.arange(len(onset_env)), sr=sr, hop_length=hop_length
    )

    if verbose:
        tempo_val = float(tempo) if hasattr(tempo, '__float__') else tempo
        print(f"[audio] Tempo: {tempo_val:.1f} BPM, Beats: {len(beat_times)}")

    return AudioAnalysis(
        duration=duration,
        tempo=float(tempo),
        beat_times=beat_times,
        downbeat_times=downbeat_times,
        onset_strength=onset_env,
        onset_times=onset_frame_times,
        sample_rate=sr,
    )


def get_onset_strength_at(analysis: AudioAnalysis, t: float) -> float:
    """Return onset strength (0-1) at time t seconds."""
    if len(analysis.onset_times) == 0:
        return 0.0
    idx = np.searchsorted(analysis.onset_times, t)
    idx = min(idx, len(analysis.onset_strength) - 1)
    return float(analysis.onset_strength[idx])


def get_scene_change_times(
    analysis: AudioAnalysis,
    strategy: str = "downbeat",
    min_interval: float = 3.0,
) -> list[float]:
    """
    Return timestamps where scenes should change.
    strategy: 'downbeat' | 'beat' | 'onset'
    """
    if strategy == "downbeat":
        times = analysis.downbeat_times
    elif strategy == "beat":
        times = analysis.beat_times
    else:
        times = analysis.onset_times

    if len(times) == 0:
        # Fallback: change every min_interval seconds
        return list(np.arange(0, analysis.duration, min_interval))

    # Filter by minimum interval
    result = [0.0]
    for t in times:
        if t - result[-1] >= min_interval:
            result.append(float(t))

    return result
