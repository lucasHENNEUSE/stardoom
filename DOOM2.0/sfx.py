"""Sons fabriqués à la volée (numpy) : nouvelles armes et arène.

Aucun fichier audio supplémentaire : tout est synthétisé au lancement.
"""
import numpy as np
import pygame as pg

from procedural import _to_sound, _freq


def _t(dur):
    sr = _freq()
    return np.linspace(0, dur, int(sr * dur), False), sr


def _lowpass(x, n):
    if n <= 1:
        return x
    return np.convolve(x, np.ones(n) / n, mode='same')


def _norm(x, peak=0.95):
    return x / (np.abs(x).max() + 1e-6) * peak


def _echo(x, sr, delays, gains):
    out = x.copy()
    for d, g in zip(delays, gains):
        k = int(sr * d)
        if k < out.size:
            out[k:] += x[:out.size - k] * g
    return out


def rifle_shot(seed=0):
    """Fusil d'assaut : claquement sec, coup de poing grave, petite résonance métallique."""
    rng = np.random.default_rng(seed + 11)
    t, sr = _t(0.42)
    noise = rng.uniform(-1, 1, t.size)
    crack = noise * np.exp(-t * 70)
    body = _lowpass(noise, 18) * np.exp(-t * 22) * 3.5
    thump = np.sin(2 * np.pi * (95 - 40 * t) * t) * np.exp(-t * 28) * 1.3
    ring = np.sin(2 * np.pi * (1650 + 120 * seed) * t) * np.exp(-t * 45) * 0.12
    tail = _lowpass(noise, 60) * np.exp(-t * 7) * 2.0
    mono = crack * 0.9 + body + thump + ring + tail * 0.6
    mono = _echo(mono, sr, (0.09,), (0.18,))
    return _to_sound(_norm(mono, 0.9))


def sniper_shot():
    """Fusil de précision : détonation énorme et un long écho qui roule."""
    rng = np.random.default_rng(77)
    t, sr = _t(1.9)
    noise = rng.uniform(-1, 1, t.size)
    crack = noise * np.exp(-t * 55)
    boom = _lowpass(noise, 40) * np.exp(-t * 9) * 5
    thump = np.sin(2 * np.pi * (62 - 22 * t) * t) * np.exp(-t * 10) * 1.6
    mono = crack * 0.8 + boom + thump
    mono = _echo(mono, sr, (0.21, 0.47, 0.83), (0.42, 0.24, 0.12))
    mono = _lowpass(mono, 3)
    return _to_sound(_norm(mono, 0.98))


def bolt():
    """Culasse du fusil de précision : clac (ouverture), glissement, clac (fermeture)."""
    rng = np.random.default_rng(5)
    t, sr = _t(0.62)
    out = np.zeros(t.size)

    def click(at, f, amp):
        k = int(at * sr)
        n = min(t.size - k, int(0.05 * sr))
        tt = t[:n]
        out[k:k + n] += (np.sin(2 * np.pi * f * tt) * 0.6 + rng.uniform(-1, 1, n)) * np.exp(-tt * 120) * amp
    click(0.0, 2400, 0.8)
    click(0.05, 1300, 0.6)
    a, b = int(0.1 * sr), int(0.32 * sr)                   # glissement de la culasse
    seg = rng.uniform(-1, 1, b - a)
    env = np.sin(np.linspace(0, np.pi, b - a))
    out[a:b] += _lowpass(seg, 6) * env * 0.35
    click(0.36, 1900, 0.9)
    click(0.42, 900, 0.7)
    return _to_sound(_norm(out, 0.7))


def casing(seed=0):
    """Douille en laiton qui rebondit sur le sol : petits tintements aigus."""
    rng = np.random.default_rng(seed + 3)
    t, sr = _t(0.4)
    out = np.zeros(t.size)
    at = 0.0
    amp = 1.0
    f = rng.uniform(4200, 5600)
    while at < 0.32 and amp > 0.1:
        k = int(at * sr)
        n = min(t.size - k, int(0.06 * sr))
        tt = t[:n]
        out[k:k + n] += (np.sin(2 * np.pi * f * tt) + 0.5 * np.sin(2 * np.pi * f * 1.51 * tt)) * np.exp(-tt * 80) * amp
        at += rng.uniform(0.05, 0.11) * amp
        amp *= 0.55
    return _to_sound(_norm(out, 0.35))


def beep(freq=880, dur=0.14):
    t, sr = _t(dur)
    env = np.minimum(1, t / 0.005) * np.exp(-t * 9)
    mono = (np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(2 * np.pi * freq * 2 * t)) * env
    return _to_sound(mono * 0.5)


def go_horn():
    """« COMBATTEZ ! » : accord montant puissant."""
    t, sr = _t(0.9)
    env = np.minimum(1, t / 0.02) * np.exp(-t * 2.8)
    mono = sum(np.sin(2 * np.pi * f * t * (1 + 0.04 * t)) for f in (220, 330, 440, 660)) * env
    mono += np.sign(np.sin(2 * np.pi * 110 * t)) * env * 0.25
    return _to_sound(_norm(mono, 0.7))


def hit_tick():
    t, sr = _t(0.07)
    mono = np.sin(2 * np.pi * 2600 * t) * np.exp(-t * 90)
    return _to_sound(mono * 0.45)


def kill_ding():
    t, sr = _t(0.45)
    a = np.sin(2 * np.pi * 1320 * t) * np.exp(-t * 9)
    b = np.zeros(t.size)
    k = int(0.09 * sr)
    b[k:] = np.sin(2 * np.pi * 1760 * t[:t.size - k]) * np.exp(-t[:t.size - k] * 7)
    return _to_sound(_norm(a + b, 0.55))


def zoom_servo():
    t, sr = _t(0.26)
    f = 300 + 900 * t / 0.26
    mono = np.sign(np.sin(2 * np.pi * np.cumsum(f) / sr)) * 0.15 * np.exp(-t * 4)
    mono = _lowpass(mono, 8)
    return _to_sound(_norm(mono, 0.25))


def power_up():
    t, sr = _t(0.8)
    f = 300 + 1400 * (t / 0.8) ** 1.5
    mono = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 2) * np.minimum(1, t / 0.02)
    mono += np.sin(2 * np.pi * np.cumsum(f * 1.5) / sr) * np.exp(-t * 3) * 0.4
    return _to_sound(_norm(mono, 0.6))


def streak_sting():
    """Petite fanfare des séries de frags."""
    t, sr = _t(0.7)
    out = np.zeros(t.size)
    for i, f in enumerate((523, 659, 784, 1046)):
        k = int(i * 0.09 * sr)
        tt = t[:t.size - k]
        out[k:] += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 6) * (0.6 + 0.2 * i)
    return _to_sound(_norm(out, 0.6))


def install(sound, gen):
    """Ajoute les nouveaux sons à l'objet Sound du jeu (silencieux si l'audio est indisponible)."""
    sound.rifle_shots = [gen(lambda k=k: rifle_shot(k)) for k in range(3)]
    sound.sniper_shot = gen(sniper_shot)
    sound.bolt = gen(bolt)
    sound.casings = [gen(lambda k=k: casing(k)) for k in range(3)]
    sound.beep = gen(beep)
    sound.beep_hi = gen(lambda: beep(1320, 0.2))
    sound.go = gen(go_horn)
    sound.hit_tick = gen(hit_tick)
    sound.kill_ding = gen(kill_ding)
    sound.zoom = gen(zoom_servo)
    sound.power_up = gen(power_up)
    sound.streak = gen(streak_sting)
