"""Beat detection for steady-tempo music.

Pipeline (numpy only, no librosa):
  1. onset envelope  - positive spectral flux over an STFT
  2. tempo estimate  - autocorrelation of the envelope, 60-200 BPM
  3. beat grid       - phase search that maximises onset energy on the grid

This deliberately targets music with a stable tempo (pop, funk, EDM,
phonk edits ...), which is exactly what beat-synced cutting needs.
It is not a general-purpose beat tracker for rubato / live recordings.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class BeatGrid:
    bpm: float
    beats: list[float]          # seconds, ascending
    confidence: float = 0.0     # 0..1, share of onset energy on the grid

    def every(self, n: int, offset: int = 0) -> list[float]:
        """Return every n-th beat (n=1: every beat, n=4: every bar in 4/4)."""
        if n < 1:
            raise ValueError("n must be >= 1")
        if offset < 0:
            raise ValueError("offset must be >= 0")
        return self.beats[offset::n]


def onset_envelope(samples: np.ndarray, sr: int,
                   frame: int = 1024, hop: int = 256) -> tuple[np.ndarray, float]:
    """Positive spectral-flux onset envelope. Returns (envelope, hop_seconds)."""
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    samples = np.asarray(samples, dtype=np.float64)
    if len(samples) < frame:
        samples = np.pad(samples, (0, frame - len(samples)))
    window = np.hanning(frame)
    n_frames = 1 + (len(samples) - frame) // hop
    # strided view -> STFT magnitudes
    idx = np.arange(frame)[None, :] + hop * np.arange(n_frames)[:, None]
    mag = np.abs(np.fft.rfft(samples[idx] * window, axis=1))
    flux = np.diff(mag, axis=0)
    flux[flux < 0] = 0.0
    env = flux.sum(axis=1)
    env = np.concatenate([[0.0], env])
    # normalise, guard silence
    peak = env.max()
    if peak > 0:
        env = env / peak
    return env, hop / sr


def estimate_tempo(env: np.ndarray, hop_s: float,
                   min_bpm: float = 60.0, max_bpm: float = 200.0) -> float:
    """Autocorrelation tempo estimate in BPM."""
    if not (math.isfinite(min_bpm) and math.isfinite(max_bpm)
            and 0 < min_bpm < max_bpm):
        raise ValueError("require 0 < min_bpm < max_bpm")
    if hop_s <= 0:
        raise ValueError("hop_s must be > 0")
    if len(env) == 0 or env.max() <= 0:
        raise ValueError("silent audio: no onsets found")
    env = env - env.mean()
    corr = np.correlate(env, env, mode="full")[len(env) - 1:]
    min_lag = int(60.0 / max_bpm / hop_s)
    max_lag = int(60.0 / min_bpm / hop_s)
    max_lag = min(max_lag, len(corr) - 1)
    if max_lag <= min_lag:
        raise ValueError("audio too short to estimate tempo")
    # slight preference for tempi near 120 BPM (avoids half/double errors)
    lags = np.arange(min_lag, max_lag + 1)
    bpms = 60.0 / (lags * hop_s)
    prior = np.exp(-0.5 * (np.log2(bpms / 120.0) / 0.9) ** 2)
    weighted = corr[min_lag:max_lag + 1] * prior
    best = int(lags[np.argmax(weighted)])
    # octave correction: autocorrelation also peaks at 2x the beat period.
    # If the half-lag (double tempo) correlates almost as strongly, the
    # faster grid is the real beat (e.g. 187 BPM funk detected as 94).
    while best // 2 >= min_lag and corr[best // 2] > 0.75 * corr[best]:
        best //= 2
    # parabolic interpolation around the peak for sub-frame period
    if 0 < best < len(corr) - 1:
        a, b, c = corr[best - 1], corr[best], corr[best + 1]
        denom = a - 2 * b + c
        if denom != 0:
            best = best + 0.5 * (a - c) / denom
    return 60.0 / (best * hop_s)


def _grid_score(env: np.ndarray, hop_s: float, period: float, phase: float) -> float:
    times = np.arange(phase, len(env) * hop_s, period)
    idx = np.clip((times / hop_s).astype(int), 0, len(env) - 1)
    # local max in a +-1 frame window tolerates small timing jitter
    score = 0.0
    for i in idx:
        score += env[max(0, i - 1):i + 2].max()
    return score


def track_beats(samples: np.ndarray, sr: int,
                bpm: float | None = None) -> BeatGrid:
    """Detect a steady beat grid. Pass bpm to skip tempo estimation."""
    if sr <= 0:
        raise ValueError("sr must be > 0")
    if len(samples) == 0:
        raise ValueError("empty audio: no samples")
    if bpm is not None and not (math.isfinite(bpm) and bpm > 0):
        raise ValueError("bpm must be a positive number")
    duration = len(samples) / sr
    env, hop_s = onset_envelope(samples, sr)
    if bpm is None:
        bpm = estimate_tempo(env, hop_s)
    period = 60.0 / bpm
    # phase search at hop resolution over one period
    phases = np.arange(0.0, period, hop_s)
    scores = [_grid_score(env, hop_s, period, p) for p in phases]
    phase = float(phases[int(np.argmax(scores))])
    beats = [round(float(t), 4) for t in np.arange(phase, duration, period)]
    # drop a leading beat that is effectively at t=0 with no onset support
    total = env.sum()
    confidence = float(min(1.0, max(scores) / total)) if total > 0 else 0.0
    return BeatGrid(bpm=round(float(bpm), 2), beats=beats, confidence=round(confidence, 3))
