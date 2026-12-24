#!/usr/bin/env python3
"""ONE BLOCK - synthesizes every sound effect and music loop from scratch.

Usage:  python3 tools/make_audio.py            (needs numpy + ffmpeg/libvorbis)

Fully deterministic, no samples. All SFX use notes of G major pentatonic, and all
music stays in key signatures containing those notes, so effects never clash with it.
Ends with an objective check of everything written; exits non-zero on failure.
"""
import os
import re
import struct
import subprocess
import sys
import wave

import numpy as np

SR = 44100
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "sounds")
TARGET_LUFS = -23.0
MAX_OGG_BYTES = 700_000


# ------------------------------------------------------------------ helpers
def hz(midi):
    return 440.0 * 2.0 ** ((midi - 69) / 12.0)


def tvec(dur):
    return np.arange(int(round(dur * SR))) / SR


def db(x):
    return 10.0 ** (x / 20.0)


def edges(x, fin=0.002, fout=0.01):
    """Raised-cosine fades so a sound starts and ends exactly on zero."""
    x = x.copy()
    a, b = max(2, int(fin * SR)), max(2, int(fout * SR))
    x[:a] *= 0.5 - 0.5 * np.cos(np.pi * np.arange(a) / a)
    x[-b:] *= 0.5 + 0.5 * np.cos(np.pi * np.arange(1, b + 1) / b)
    return x


def band_noise(n, centre, width_oct, seed):
    """Noise with a gaussian spectrum in log-frequency: soft, never hissy."""
    spec = np.fft.rfft(np.random.default_rng(seed).standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / SR)
    f[0] = 1e-3
    spec *= np.exp(-0.5 * (np.log2(f / centre) / width_oct) ** 2)
    spec[0] = 0
    x = np.fft.irfft(spec, n)
    return x / np.max(np.abs(x))


def bump_env(t, peak, dur, sharp=1.0):
    """Smooth 0 -> 1 -> 0 envelope with its maximum at `peak`."""
    u = np.clip(t / dur, 0, 1)
    p = peak / dur
    w = np.where(u < p, 0.5 * u / p, 0.5 + 0.5 * (u - p) / (1 - p))
    return np.sin(np.pi * w) ** (2 * sharp)


def sweep(t, f0, f1, tau):
    f = f1 + (f0 - f1) * np.exp(-t / tau)
    return np.sin(2 * np.pi * np.cumsum(f) / SR)


# -------------------------------------------------------------- instruments
def additive(f, dur, partials, attack, seed=None, knock=0.0):
    """partials: (ratio, amplitude, decay seconds)."""
    t = tvec(dur)
    x = np.zeros_like(t)
    for ratio, amp, tau in partials:
        if f * ratio < 9000:
            x += amp * np.sin(2 * np.pi * f * ratio * t) * np.exp(-t / tau)
    x *= 1 - np.exp(-t / attack)
    if knock:
        x += knock * band_noise(len(t), 900, 0.7, seed) * np.exp(-t / 0.008)
    return edges(x, 0.0015, min(0.15, dur * 0.3))


def marimba(f, dur=1.4, bright=1.0):
    k = (260.0 / f) ** 0.45
    return additive(f, dur, [(1, 1, 0.42 * k), (2, 0.05, 0.25 * k), (3.93, 0.2 * bright, 0.10 * k),
                             (9.2, 0.035 * bright, 0.03)], 0.0025, 11, 0.07 * bright)


def felt(f, dur=2.4):
    k = (300.0 / f) ** 0.4
    return additive(f, dur, [(1, 1, 0.75 * k), (2.001, 0.22, 0.5 * k), (3.003, 0.07, 0.3 * k),
                             (4.01, 0.025, 0.18 * k)], 0.006, 12, 0.035)


def glass(f, dur=3.4):
    k = (600.0 / f) ** 0.4
    return additive(f, dur, [(1, 1, 1.1 * k), (1.003, 0.35, 1.2 * k), (2.0, 0.16, 0.7 * k),
                             (2.76, 0.09, 0.35 * k), (5.4, 0.03, 0.12 * k)], 0.006)


def bubble(f, dur, rise=1.35, tau=0.03, decay=0.05):
    t = tvec(dur)
    return sweep(t, f / rise, f, tau) * (1 - np.exp(-t / 0.004)) * np.exp(-t / decay)


def thud(f, dur, tau, seed, tone=700):
    """Felt mallet on wood; keeps energy above 250 Hz so phones can play it."""
    t = tvec(dur)
    x = sweep(t, f * 1.5, f, 0.015) * np.exp(-t / tau)
    x += 0.35 * np.sin(2 * np.pi * f * 2.42 * t) * np.exp(-t / (tau * 0.5))
    x += 0.30 * band_noise(len(t), tone, 0.6, seed) * np.exp(-t / (tau * 0.35))
    return x * (1 - np.exp(-t / 0.002))


# ---------------------------------------------------------------------- SFX
def layer(dur, *parts):
    """parts: (start seconds, gain, signal)."""
    out = np.zeros(int(round(dur * SR)))
    for at, gain, sig in parts:
        i = int(at * SR)
        m = min(len(sig), len(out) - i)
        out[i:i + m] += gain * sig[:m]
    return out


def room(x, amount, tau=0.12, seed=77):
    """Tiny warm room tail, truncated to the input length."""
    t = tvec(min(len(x) / SR, tau * 5))
    ir = band_noise(len(t), 1100, 0.9, seed) * np.exp(-t / tau) * (1 - np.exp(-t / 0.008))
    ir /= np.sqrt(np.sum(ir ** 2))
    n = len(x) + len(ir)
    return x + amount * np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(ir, n), n)[:len(x)]


def glide_noise(dur, f0, f1, width, seed, bands=8):
    """Band noise whose centre moves from f0 to f1 (crossfaded fixed bands)."""
    t = tvec(dur)
    pos = t / dur * (bands - 1)
    out = np.zeros_like(t)
    for i in range(bands):
        w = np.clip(1 - np.abs(pos - i), 0, 1)
        out += np.sqrt(w) * band_noise(len(t), f0 * (f1 / f0) ** (i / (bands - 1)), width, seed + i)
    return out


def make_sfx():
    s = {}   # name -> (signal, peak dBFS, fade-out seconds)

    s["step"] = (thud(294, 0.08, 0.016, 1, 520), -18, 0.025)

    t = tvec(0.15)
    scrape = glide_noise(0.15, 480, 750, 0.45, 20) * bump_env(t, 0.035, 0.15)
    s["push"] = (layer(0.15, (0, 0.55, scrape), (0.012, 0.8, thud(262, 0.135, 0.028, 2, 600))), -8, 0.04)

    t = tvec(0.35)
    air = glide_noise(0.35, 1300, 3000, 0.35, 30) * bump_env(t, 0.1, 0.35)
    ring = (np.sin(2 * np.pi * hz(86) * t) + 0.6 * np.sin(2 * np.pi * hz(91) * t + 1)) \
        * bump_env(t, 0.13, 0.35, 1.3)
    s["slide"] = (0.6 * air + 0.13 * ring, -9, 0.08)

    s["place"] = (room(layer(0.38, (0, 0.75, marimba(hz(74), 0.38)), (0.085, 1.0, marimba(hz(79), 0.295)),
                             (0, 0.3, thud(196, 0.1, 0.02, 3))), 0.22), -6, 0.1)
    s["unplace"] = (layer(0.2, (0, 0.8, marimba(hz(74), 0.2, 0.3)), (0.05, 0.6, marimba(hz(71), 0.15, 0.3))),
                    -13, 0.07)
    s["bump"] = (thud(233, 0.11, 0.022, 4, 480), -9, 0.035)

    click = thud(440, 0.05, 0.008, 5, 1300)
    s["switch_on"] = (layer(0.2, (0, 0.5, click), (0.02, 0.8, bubble(hz(74), 0.18, 1.3, 0.02, 0.045)),
                            (0.045, 0.35, marimba(hz(79), 0.155, 0.5))), -8, 0.06)
    s["switch_off"] = (layer(0.2, (0, 0.5, click), (0.02, 0.8, bubble(hz(67), 0.18, 0.78, 0.025, 0.045)),
                             (0.045, 0.25, marimba(hz(62), 0.155, 0.4))), -9, 0.06)

    t = tvec(0.36)
    up = glide_noise(0.36, 380, 950, 0.45, 40) * bump_env(t, 0.13, 0.36)
    s["door_open"] = (room(layer(0.38, (0, 0.4, up), (0.03, 0.55, marimba(hz(67), 0.35, 0.6)),
                                 (0.11, 0.6, marimba(hz(71), 0.27, 0.6)), (0.19, 0.7, marimba(hz(74), 0.19, 0.6))),
                           0.18), -7, 0.1)
    t = tvec(0.22)
    down = glide_noise(0.22, 900, 380, 0.45, 50) * bump_env(t, 0.09, 0.22)
    s["door_close"] = (layer(0.34, (0, 0.4, down), (0.02, 0.4, marimba(hz(71), 0.3, 0.4)),
                             (0.1, 0.4, marimba(hz(67), 0.24, 0.4)), (0.17, 0.9, thud(247, 0.17, 0.032, 6))), -8, 0.06)

    t = tvec(0.42)
    shimmer = sum(np.sin(2 * np.pi * hz(m) * t + 0.9 * np.sin(2 * np.pi * (5 + i) * t + i))
                  * bump_env(t, 0.08 + 0.05 * i, 0.42, 1.5) for i, m in enumerate((74, 79, 83, 86, 91)))
    puff = glide_noise(0.42, 700, 2400, 0.4, 60) * bump_env(t, 0.16, 0.42)
    s["portal"] = (room(0.5 * shimmer + 0.3 * puff, 0.25), -8, 0.1)

    s["button"] = (layer(0.07, (0, 1, bubble(hz(79), 0.07, 1.25, 0.008, 0.014)),
                         (0, 0.25, thud(392, 0.05, 0.008, 7, 1100))), -10, 0.02)
    t = tvec(0.13)
    s["undo"] = (sweep(t, hz(79), hz(69), 0.045) * bump_env(t, 0.03, 0.13)
                 + 0.15 * glide_noise(0.13, 1200, 600, 0.4, 70) * bump_env(t, 0.045, 0.13), -10, 0.03)
    s["hint"] = (room(layer(0.55, (0, 0.7, glass(hz(76), 0.55)), (0.12, 0.85, glass(hz(83), 0.43))), 0.3), -8, 0.2)
    s["star"] = (room(layer(0.42, (0, 0.3, bubble(hz(79), 0.1, 1.6, 0.02, 0.03)),
                            (0.015, 0.9, marimba(hz(79), 0.4)), (0.05, 0.4, glass(hz(86), 0.37)),
                            (0.08, 0.15, glass(hz(91), 0.34))), 0.25), -7, 0.14)

    arp = [(0.00, 67, .7), (0.13, 74, .7), (0.26, 71, .7), (0.39, 76, .8), (0.52, 74, .8), (0.70, 79, 1.0),
           (0.70, 71, .45), (0.70, 62, .5), (0.86, 83, .35), (0.98, 86, .25)]
    s["complete"] = (room(layer(1.65, *[(a, g, marimba(hz(m), 1.65 - a)) for a, m, g in arp],
                                *[(0.70, 0.22, glass(hz(m), 0.95)) for m in (67, 74, 79)]), 0.35, 0.25), -6, 0.45)
    s["unlock"] = (room(layer(0.95, (0, 0.5, thud(330, 0.08, 0.012, 8, 1000)), (0.07, 0.4, thud(440, 0.08, 0.012, 9, 1200)),
                              (0.15, 0.7, marimba(hz(69), 0.8)), (0.27, 0.9, marimba(hz(76), 0.68)),
                              (0.27, 0.3, glass(hz(81), 0.68)), (0.36, 0.2, glass(hz(88), 0.59))), 0.3, 0.2), -7, 0.3)

    for name, (x, peak, fout) in s.items():
        # High-pass around 70 Hz: removes DC and rumble that phones cannot play.
        n = len(x) + SR // 10
        f = np.fft.rfftfreq(n, 1 / SR)
        x = np.fft.irfft(np.fft.rfft(x, n) * (f ** 4 / (f ** 4 + 70.0 ** 4)), n)[:len(x)]
        x = edges(x, 0.0015, fout)
        x *= db(peak) / np.max(np.abs(x))
        pcm = np.round(x * 32767).astype("<i2")
        with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())
    return list(s)


# -------------------------------------------------------------------- music
class Loop:
    """Circular stereo buffer: anything past the end wraps to the start."""

    def __init__(self, bpm, bars, seed):
        # Whole number of long Vorbis hops, so both ends of the loop encode identically.
        self.n = int(round(bars * 4 * 60.0 / bpm * SR / 1024)) * 1024
        self.beat = self.n / SR / (bars * 4)
        self.dry = np.zeros((2, self.n))
        self.wet = np.zeros((2, self.n))
        self.rng = np.random.default_rng(seed)
        self.cache = {}

    def _add(self, buf, sig, at):
        idx = (int(at * SR) + np.arange(sig.shape[-1])) % self.n
        buf[:, idx] += sig          # a note is always shorter than the loop

    def note(self, inst, midi, beat, vel, send, pan=None):
        key = (inst, midi)
        if key not in self.cache:
            self.cache[key] = inst(hz(midi))
        if pan is None:
            pan = np.clip((midi - 70) / 40, -0.35, 0.35)
        vel *= 1 + 0.12 * self.rng.uniform(-1, 1)
        a = (pan + 1) * np.pi / 4
        sig = self.cache[key] * vel * np.array([[np.cos(a)], [np.sin(a)]])
        at = beat * self.beat + self.rng.uniform(0, 0.012)
        self._add(self.dry, sig, at)
        self._add(self.wet, sig * send, at)

    def pad(self, notes, beat, beats, vel, send, attack=1.6, release=3.0, colour=0.18):
        hold = beats * self.beat
        t = tvec(hold + release)
        env = np.sin(np.pi / 2 * np.clip(t / attack, 0, 1)) ** 2 \
            * np.cos(np.pi / 2 * np.clip((t - hold) / release, 0, 1)) ** 2
        sig = np.zeros((2, len(t)))
        for m in notes:
            f = hz(m)
            level = min(1.0, (300 / f) ** 0.5)
            for ch in (0, 1):
                for cents in (-4, 3) if ch == 0 else (-3, 4):
                    ph = 2 * np.pi * f * 2 ** (cents / 1200) * t + self.rng.uniform(0, 2 * np.pi)
                    sig[ch] += level * (np.sin(ph) + colour * np.sin(2 * ph) + colour * 0.35 * np.sin(3 * ph))
        sig *= env * vel / len(notes)
        self._add(self.dry, sig, beat * self.beat)
        self._add(self.wet, sig * send, beat * self.beat)

    def air(self, centre, width, level, cycles):
        """Very quiet breathing noise; an integer number of cycles keeps it periodic."""
        ph = 2 * np.pi * np.arange(self.n) / self.n * cycles
        for ch in (0, 1):
            x = band_noise(self.n, centre, width, int(self.rng.integers(1 << 30)))
            self.dry[ch] += level * x * (0.5 - 0.5 * np.cos(ph + 0.5 * ch)) ** 1.5

    def render(self, tau, centre=900):
        """Circular convolution reverb plus a circular high-pass, so the loop stays seamless."""
        f = np.fft.rfftfreq(self.n, 1 / SR)
        hp = f ** 4 / (f ** 4 + 55.0 ** 4)
        t = tvec(min(tau * 6, self.n / SR))
        out = np.empty((2, self.n))
        for ch in (0, 1):
            ir = np.zeros(self.n)
            ir[:len(t)] = (band_noise(len(t), centre, 1.0, 900 + ch) * np.exp(-t / tau)
                           + 0.4 * band_noise(len(t), centre * 2.5, 0.8, 910 + ch) * np.exp(-t / (tau * 0.45))) \
                * (1 - np.exp(-t / 0.03))
            ir /= np.sqrt(np.sum(ir ** 2))
            out[ch] = np.fft.irfft(hp * (np.fft.rfft(self.dry[ch])
                                         + np.fft.rfft(self.wet[ch]) * np.fft.rfft(ir)), self.n)
        # Put the file boundary 150 ms ahead of the downbeat, away from any attack.
        return np.roll(out, int(0.15 * SR), axis=1)


def melody(loop, inst, bars, vel, send, echo=0.0, echo_beats=1.5):
    for bar, notes in enumerate(bars):
        for beat, midi in notes:
            v = vel * (1.0 if beat == 0 else 0.85)
            loop.note(inst, midi, bar * 4 + beat, v, send)
            if echo:
                loop.note(inst, midi, bar * 4 + beat + echo_beats, v * echo, send, pan=0.4 if bar % 2 else -0.4)


def music_menu():
    """D major, felt piano over a warm pad."""
    lp = Loop(72, 16, 101)
    chords = [(50, 57, 64, 66), (47, 57, 62, 66), (55, 59, 62, 66), (57, 62, 64, 69),
              (54, 57, 62, 64), (55, 59, 62, 69), (52, 59, 62, 67), (57, 61, 64, 71)]
    for i, c in enumerate(chords):
        lp.pad(c, i * 8, 8, 0.42, 0.35)
        lp.note(felt, c[0], i * 8, 0.32, 0.2, 0)
        for beat, k in ((1.5, 1), (3, 2), (5.5, 3), (7, 2)):
            lp.note(felt, c[k], i * 8 + beat, 0.17, 0.35)
    melody(lp, felt, [
        [(0, 78), (2.5, 74)], [(1, 76)], [(0, 73), (2.5, 69)], [],
        [(0, 71), (1.5, 74), (3, 78)], [(2, 76)], [(0.5, 74), (3, 71)], [],
        [(0, 78), (2.5, 81)], [(1, 76)], [(0, 74), (2.5, 71)], [(2, 69)],
        [(0, 67), (1.5, 71), (3, 74)], [(2, 78)], [(0, 76)], []], 0.40, 0.45)
    return lp.render(0.8)


def music_garden():
    """G major pentatonic, marimba with a light off-beat accompaniment."""
    lp = Loop(80, 16, 202)
    chords = [(55, 59, 62, 69), (52, 59, 62, 67), (48, 55, 62, 64), (50, 57, 62, 67)] * 2
    for i, c in enumerate(chords):
        lp.pad(c, i * 8, 8, 0.36, 0.3, colour=0.12)
        lp.note(marimba, c[0], i * 8, 0.42, 0.15, 0)
        lp.note(marimba, c[1], i * 8 + 4, 0.26, 0.15, 0)
        for beat, k in ((1.5, 2), (2.5, 3), (5.5, 2), (6.5, 1)):
            lp.note(marimba, c[k], i * 8 + beat, 0.17, 0.25)
    melody(lp, marimba, [
        [(0, 74), (1, 76), (2.5, 71)], [(1.5, 69)], [(0, 67), (1, 71), (2.5, 74)], [],
        [(0, 76), (1.5, 74), (3, 69)], [(1, 67)], [(0.5, 69), (2, 74)], [],
        [(0, 79), (1, 76), (2.5, 74)], [(1.5, 71)], [(0, 74), (1, 71), (2.5, 67)], [],
        [(0, 64), (1.5, 67), (3, 69)], [(1, 74)], [(0.5, 71), (2, 69)], []], 0.46, 0.35)
    for bar, m in ((3, 83), (7, 86), (11, 83), (15, 81)):      # small answering chirps
        lp.note(marimba, m, bar * 4 + 1, 0.13, 0.7, 0.35)
        lp.note(marimba, m - 7 if m != 83 else 79, bar * 4 + 1.5, 0.10, 0.7, 0.35)
    return lp.render(0.55)


def music_ice():
    """E dorian, glass bells with echoes in cold air."""
    lp = Loop(66, 16, 303)
    chords = [(52, 59, 66, 67), (57, 61, 64, 71), (55, 59, 66, 69), (50, 57, 64, 66)] * 2
    for i, c in enumerate(chords):
        lp.pad([m + 12 if m < 55 else m for m in c], i * 8, 8, 0.30, 0.6, 2.2, 3.5, 0.08)
        lp.pad(c[:1], i * 8, 8, 0.10, 0.2, 2.0, 3.0, 0.3)
    melody(lp, glass, [
        [(0, 83), (2, 78)], [(1, 76)], [(0, 81), (2.5, 76)], [],
        [(0.5, 74), (2, 78)], [(1, 83)], [(0, 81)], [(1, 78)],
        [(0, 88), (2, 83)], [(1, 78)], [(0, 76), (2.5, 81)], [],
        [(0.5, 83), (2, 81)], [(1, 74)], [(0, 76)], []], 0.26, 0.8, 0.35)
    lp.air(2200, 0.5, 0.022, 4)
    return lp.render(1.2, 1200)


def music_space():
    """C lydian, slow pads and a soft floating arpeggio."""
    lp = Loop(64, 16, 404)
    chords = [(48, 55, 64, 66, 71), (50, 57, 62, 66, 76), (52, 59, 62, 67, 74), (48, 55, 62, 66, 69)]
    for i, c in enumerate(chords):
        lp.pad(c, i * 16, 16, 0.55, 0.6, 3.2, 5.0, 0.16)
    arp = [0, 1, 2, 4, 3, 2]                                    # six-step figure drifts across the bar
    for step in range(16 * 4):
        c = chords[step // 16]
        swell = 0.5 - 0.5 * np.cos(2 * np.pi * step / 32)       # arps breathe in and out
        if swell > 0.08:
            lp.note(felt, c[arp[step % 6]] + 12, step + 0.5, 0.15 * swell, 0.8, 0.45 * np.sin(step * 0.7))
    melody(lp, glass, [
        [(0, 78)], [(2, 76)], [(0, 71)], [], [(0, 81)], [(2, 78)], [(0, 74)], [],
        [(0, 83)], [(2, 79)], [(0, 76)], [], [(0, 74)], [(2, 78)], [(0, 79)], []], 0.15, 0.9, 0.4, 3)
    return lp.render(1.6, 800)


# ------------------------------------------------------- encoding & checking
def run(cmd, data=None):
    p = subprocess.run(cmd, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode:
        sys.exit("ffmpeg failed:\n" + p.stderr.decode(errors="replace"))
    return p


def loudness(args, data=None):
    err = run(["ffmpeg", "-hide_banner", "-nostats", *args, "-af", "ebur128=peak=true", "-f", "null", "-"],
              data).stderr.decode()
    tail = err[err.rindex("Summary:"):]
    return (float(re.search(r"I:\s+(-?[\d.]+) LUFS", tail).group(1)),
            float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail).group(1)),
            float(re.search(r"LRA:\s+(-?[\d.]+) LU", tail).group(1)))


RAW = ["-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-"]


def ogg_crc_table():
    table = []
    for i in range(256):
        r = i << 24
        for _ in range(8):
            r = ((r << 1) ^ 0x04C11DB7 if r & 0x80000000 else r << 1) & 0xFFFFFFFF
        table.append(r)
    return table


CRC = ogg_crc_table()


def ogg_packets(data):
    """Split a single-stream Ogg file into packets; also returns the last granule position."""
    packets, cur, pos, granule = [], b"", 0, 0
    while pos < len(data):
        assert data[pos:pos + 4] == b"OggS"
        granule = struct.unpack_from("<q", data, pos + 6)[0]
        lacing = data[pos + 27:pos + 27 + data[pos + 26]]
        pos += 27 + len(lacing)
        for size in lacing:
            cur += data[pos:pos + size]
            pos += size
            if size < 255:
                packets.append(cur)
                cur = b""
    return packets, granule


def ogg_page(packets, granule, flags, seq):
    lacing = b"".join(b"\xff" * (len(p) // 255) + bytes([len(p) % 255]) for p in packets)
    assert len(lacing) <= 255
    page = bytearray(b"OggS" + struct.pack("<BBqIIIB", 0, flags, granule, 1, seq, 0, len(lacing))
                     + lacing + b"".join(packets))
    crc = 0
    for byte in page:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ CRC[(crc >> 24) ^ byte]
    page[22:26] = struct.pack("<I", crc)
    return bytes(page)


def cut_loop(data, start, length):
    """Cut `length` samples starting near `start` out of a Vorbis file without re-encoding.

    Vorbis distorts the outermost samples of a file, which clicks when it is looped. Here
    the encoder saw real audio beyond both ends of the loop, so its edges are as clean as
    its middle. Returns (new file, actual start), the latter on a packet boundary.
    """
    packets, total = ogg_packets(data)
    head, audio = packets[:3], packets[3:]
    short, long_ = 1 << (head[0][28] & 15), 1 << (head[0][28] >> 4)
    blocks = [long_ if p[0] & 2 else short for p in audio]     # libvorbis: mode 0 short, mode 1 long
    ends = np.cumsum([0] + [(a + b) // 4 for a, b in zip(blocks, blocks[1:])])
    assert ends[-2] < total <= ends[-1], "unexpected Vorbis packet layout"
    # The first kept packet only primes the overlap; output begins at ends[first].
    # Prefer the cut nearest `start` where the packets around both ends are identical.
    at = {int(e): i for i, e in enumerate(ends)}
    best = None
    for i, e in enumerate(ends[:-2]):
        k = at.get(int(e) + length)
        if i and k and k + 1 < len(audio) and audio[i - 1:i + 2] == audio[k - 1:k + 2]:
            if best is None or abs(e - start) < abs(ends[best] - start):
                best = i
    if best is None:
        sys.exit("no seamless cut point found")
    first, last = best, at[int(ends[best]) + length]
    out = [ogg_page(head[:1], 0, 2, 0), ogg_page(head[1:], 0, 0, 1)]
    page, segs = [], 0
    for i in range(first, last + 1):
        page.append(audio[i])
        segs += len(audio[i]) // 255 + 1
        done = i == last
        if done or len(page) == 16 or segs > 220:
            granule = length if done else int(ends[i] - ends[first])
            out.append(ogg_page(page, granule, 4 if done else 0, len(out)))
            page, segs = [], 0
    return b"".join(out), int(ends[first])


def write_music(name, x):
    x = x * (0.1 / np.max(np.abs(x)))
    x *= db(TARGET_LUFS - loudness(RAW, x.T.astype("<f4").tobytes())[0])
    wrap = 64 * 1024
    padded = np.concatenate([x[:, -wrap:], x, x[:, :wrap]], axis=1)
    data = run(["ffmpeg", "-hide_banner", *RAW, "-map_metadata", "-1", "-c:a", "libvorbis", "-q:a", "3",
                "-fflags", "+bitexact", "-flags:a", "+bitexact", "-f", "ogg", "-"],
               padded.T.astype("<f4").tobytes()).stdout
    data, start = cut_loop(data, wrap, x.shape[1])
    with open(os.path.join(OUT, name + ".ogg"), "wb") as f:
        f.write(data)
    return np.roll(x, wrap - start, axis=1)                    # what the file should decode to


def dbfs(v):
    return 20 * np.log10(max(float(v), 1e-9))


def check(sfx, music):
    ok = True
    print(f"{'file':18}{'dur s':>8}{'peak dB':>9}{'DC':>10}{'KB':>7}")
    for name in sfx:
        path = os.path.join(OUT, name + ".wav")
        with wave.open(path) as w:
            fmt = (w.getframerate(), w.getnchannels(), w.getsampwidth())
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768
        peak, dc = np.max(np.abs(x)), np.mean(x)
        good = fmt == (SR, 1, 2) and peak <= db(-5.9) and abs(dc) < 1e-3 and max(abs(x[0]), abs(x[-1])) < 1e-3
        ok &= good
        print(f"{name + '.wav':18}{len(x) / SR:8.3f}{dbfs(peak):9.1f}{dc:10.1e}{os.path.getsize(path) / 1000:7.1f}"
              + ("" if good else "  FAIL"))
    print(f"\n{'file':18}{'dur s':>8}{'peak dB':>9}{'DC':>10}{'KB':>7}{'LUFS':>8}{'TP dB':>7}{'LRA':>6}"
          f"{'seam':>9}{'near seam':>10}{'seam err dB':>12}")
    for name, src in music.items():
        path = os.path.join(OUT, name + ".ogg")
        raw = run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-"]).stdout
        x = np.frombuffer(raw, "<f4").reshape(-1, 2).T
        size = os.path.getsize(path)
        lufs, tp, lra = loudness(["-i", path])
        # A click is a spike in the second difference: compare the loop point with the rest.
        bend = np.abs(np.diff(np.concatenate([x[:, -2:], x, x[:, :2]], axis=1), 2))
        seam = max(np.max(bend[:, :2]), np.max(bend[:, -2:]))
        near = max(np.max(bend[:, 2:2205]), np.max(bend[:, -2205:-2]))
        same = x.shape == src.shape                            # sample-exact length after decoding
        # Codec error in the 20 ms either side of the seam, relative to the music itself.
        err = np.nan
        if same:
            w = np.r_[-882:882]
            err = dbfs(np.sqrt(np.mean((x[:, w] - src[:, w]) ** 2))) - dbfs(np.sqrt(np.mean(src ** 2)))
        good = (same and seam < 2 * near and err < -20 and size < MAX_OGG_BYTES and tp < -3
                and abs(lufs - TARGET_LUFS) < 0.6 and 40 <= x.shape[1] / SR <= 64 and abs(np.mean(x)) < 1e-3)
        ok &= bool(good)
        print(f"{name + '.ogg':18}{x.shape[1] / SR:8.2f}{dbfs(np.max(np.abs(x))):9.1f}{np.mean(x):10.1e}"
              f"{size / 1000:7.0f}{lufs:8.1f}{tp:7.1f}{lra:6.1f}{seam:9.5f}{near:10.5f}{err:12.1f}"
              + ("" if good else "  FAIL"))
    return ok


def main():
    os.makedirs(OUT, exist_ok=True)
    sfx = make_sfx()
    music = {f.__name__: write_music(f.__name__, f()) for f in (music_menu, music_garden, music_ice, music_space)}
    if not check(sfx, music):
        sys.exit("audio check FAILED")
    print("\naudio check OK")


if __name__ == "__main__":
    main()
