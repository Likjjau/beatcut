import numpy as np
import pytest

from beatcut.beats import BeatGrid, estimate_tempo, onset_envelope, track_beats

SR = 22050


def click_track(bpm: float, seconds: float = 12.0, offset: float = 0.25):
    """Synthetic kick-like clicks on a steady grid."""
    t = np.arange(int(SR * seconds)) / SR
    samples = np.zeros_like(t)
    period = 60.0 / bpm
    for beat in np.arange(offset, seconds, period):
        i = int(beat * SR)
        burst = np.exp(-np.arange(2000) / 300.0) * np.sin(
            2 * np.pi * 120 * np.arange(2000) / SR)
        samples[i:i + 2000] += burst[:max(0, len(samples) - i)]
    return samples


@pytest.mark.parametrize("bpm", [90, 120, 140])
def test_tempo_estimation(bpm):
    env, hop = onset_envelope(click_track(bpm), SR)
    assert estimate_tempo(env, hop) == pytest.approx(bpm, abs=3)


def test_beat_grid_phase_and_spacing():
    grid = track_beats(click_track(120, offset=0.25), SR)
    assert grid.bpm == pytest.approx(120, abs=3)
    diffs = np.diff(grid.beats)
    assert np.allclose(diffs, 0.5, atol=0.02)
    # first beat lands on a click (0.25 + k*0.5), within one hop-ish
    assert min(abs(b - 0.25) for b in grid.beats) < 0.05


def test_bpm_override():
    grid = track_beats(click_track(120), SR, bpm=60)
    assert grid.bpm == 60
    assert np.allclose(np.diff(grid.beats), 1.0, atol=0.01)


def test_silence_rejected():
    with pytest.raises(ValueError):
        track_beats(np.zeros(SR * 4), SR)


def test_every():
    grid = BeatGrid(bpm=120, beats=[0.0, 0.5, 1.0, 1.5, 2.0])
    assert grid.every(2) == [0.0, 1.0, 2.0]
    assert grid.every(1) == grid.beats
    with pytest.raises(ValueError):
        grid.every(0)


@pytest.mark.parametrize("bpm", [0, -120, float("inf"), float("nan")])
def test_invalid_bpm_override_rejected(bpm):
    with pytest.raises(ValueError):
        track_beats(click_track(120), SR, bpm=bpm)


def test_every_negative_offset_rejected():
    grid = BeatGrid(bpm=120, beats=[0.0, 0.5, 1.0])
    with pytest.raises(ValueError):
        grid.every(2, offset=-1)
