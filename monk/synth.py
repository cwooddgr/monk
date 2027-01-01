"""Small offline stereo instrument rack. All times in seconds unless marked."""
from __future__ import annotations

import io
import wave
from functools import lru_cache

import numpy as np
from scipy import signal

from .score import DRUMS

RATE = 44100
TAU = 2 * np.pi
sin, exp = np.sin, np.exp


def filtered(x, cutoff, mode="lowpass"):
    return signal.sosfilt(signal.butter(2, cutoff, mode, fs=RATE, output="sos"), x)


def drum(key, seed):
    length = {36: .58, 38: .34, 37: .15, 42: .13, 46: .6, 39: .4, 70: .18, 49: 2.3}[key]
    t = np.arange(round(RATE * length)) / RATE
    noise = np.random.default_rng(seed).standard_normal(len(t))
    if key == DRUMS["kick"]:
        phase = TAU * (49*t + 1.35*(1-exp(-t*65)) + .13*(1-exp(-t*650)))
        x = .82*np.tanh(1.65*sin(phase)*exp(-t*10))
        x += .24*filtered(noise, 4300)*exp(-t*250)
    elif key == DRUMS["snare"]:
        body = sin(TAU*(178*t + .37*(1-exp(-t*115))))
        x = .32*body*exp(-t*23) + .12*sin(TAU*326*t)*exp(-t*43)
        x += .32*filtered(noise, [780, 5700], "bandpass")*exp(-t*21)
    elif key == DRUMS["rim"]:
        x = .34*(sin(TAU*487*t)+sin(TAU*1730*t))*exp(-t*105)
        x += .21*filtered(noise, 5600)*exp(-t*74)
    elif key == DRUMS["clap"]:
        bursts = sum(exp(-np.maximum(t-d, 0)*300)*(t >= d) for d in (0, .009, .021))
        x = .63*filtered(noise, [820, 5900], "bandpass")*(bursts + .58*exp(-t*16))
    else:
        decay = {42: 52, 46: 9, 70: 37, 49: 2.4}[key]
        metal = sum(sin(TAU*f*t) for f in (4173, 5591, 6621, 8920, 10373))
        hiss = filtered(noise, [5950, 13500], "bandpass")
        x = (.275*hiss + .021*metal)*exp(-t*decay)
        if key == DRUMS["shaker"]:
            x = .39*hiss*(1-exp(-t*90))*exp(-t*decay)
    return x * np.minimum(1, t*2500) * np.minimum(1, (length-t)*100)


@lru_cache(maxsize=96)
def _steel_string(key, variation, frames):
    """Pluck a dispersive string and couple it to the guitar body."""
    rng = np.random.default_rng(3000 + 7*key + variation)
    t = np.arange(frames) / RATE
    f = 440 * 2**((key-69 + rng.uniform(-.023, .023))/12)
    # High partials start slightly sharp and decay much faster than the fundamental.
    phase = TAU*f*(t + .00023*(1-exp(-t*27)))
    pick = rng.uniform(.095, .185)
    x = np.zeros_like(t)
    for n in range(1, min(65, int(14800/f))):
        hz = f*n
        decay = .84 + hz*.00135 + n*n*.011
        if n > 6 and hz > 5000:
            decay += (hz-5000)*.007
        # The pick position creates notches in the harmonic series.
        amplitude = sin(np.pi*n*pick)*rng.uniform(.7, 1.2)/n**.96
        x += amplitude*sin(phase*n*(1+.000018*n*n)+rng.uniform(-1.8, 1.8))*exp(-t*decay)
    # Brief pick scrape and decaying air, top and back resonances.
    noise = rng.standard_normal(frames)
    x += filtered(noise, [1600, 9400], "bandpass")*.46*exp(-t*85)
    x += filtered(noise, [180, 2600], "bandpass")*.40*exp(-t*58)
    body = .42*x
    for hz, q, gain in [(101, 6, .42), (192, 5, .88), (378, 4, .38),
                        (735, 3, .30), (2180, 2, .49), (3990, 3, .55)]:
        b, a = signal.iirpeak(hz, q, fs=RATE)
        body += gain*signal.lfilter(b, a, x)
    return (.41*body*(1-exp(-t*1800))).astype("f")


def acoustic(key, duration, velocity):
    frames = round(RATE*(duration+.21))
    # Cache half-second blocks of ringing string, then damp when the player lifts.
    block = RATE//2
    length = ((frames+block-1)//block)*block
    tone = _steel_string(key, velocity % 5, length)[:frames]
    return tone*exp(-np.maximum(0, np.arange(frames)/RATE-duration)/.032)


def pitched(voice, key, duration, velocity):
    if voice == "acoustic":
        return acoustic(key, duration, velocity)
    release = {"keys": .095, "pad": .32, "vibes": .21, "bass": .028,
               "pluck": .058, "lead": .052}[voice]
    length = duration + release*6
    t = np.arange(round(RATE*length)) / RATE
    f = 440 * 2**((key-69)/12)
    p = TAU*f*t
    v = velocity / 127
    attack = .004
    if voice == "keys":
        # Electric piano. The tine's bright attack dies faster than the body.
        p += .0018*f*sin(TAU*.84*t)
        tine = (1.35*v**2*exp(-t*5) + .065)*sin(p*2.001)
        x = sin(p + tine) + .31*v*sin(p*2.003)*exp(-t*2.6)
        x += .18*v*sin(3.997*p)*exp(-t*13)
        x *= .285*exp(-t*(.6 + f/1450))*(.95 + .05*sin(TAU*4.7*t))
    elif voice == "bass":
        p += .16*(1-exp(-t*70))
        x = sin(p) + .4*sin(2*p)*exp(-t*2) + .24*sin(3*p)*exp(-t*6)
        x += .17*sin(5*p)*exp(-t*32)
        x = .57*np.tanh(1.3*x)*exp(-t*.97)
    elif voice == "vibes":
        x = sin(p) + .47*v*sin(3.99*p)*exp(-t*6) + .19*v*sin(4.97*p)*exp(-t*14)
        x *= .32*exp(-t*1.35)*(.9+.1*sin(TAU*5.2*t))
    elif voice == "pad":
        attack = .16
        x = .086*(sin(p*.997)+sin(p*1.003)+sin(p)+.54*sin(2*p)+.29*sin(3*p))
    elif voice == "pluck":
        x = sum(sin(i*p)*exp(-t*(1.7+.75*i))/i for i in range(1, min(11, int(20000/f))))
        x *= .42
        attack = .0015
    elif voice == "lead":
        attack = .022
        p += .002*f*sin(TAU*5.35*t)*(1-exp(-t*3))
        x = .33*(sin(p)+.26*sin(2*p)+.13*sin(3*p)+.08*sin(4*p))
    return x*(1-exp(-t/attack))*exp(-np.maximum(0, t-duration)/release)


def wrap_add(dest, source, start):
    """Fold tails across the loop point, including for very short loops."""
    while len(source):
        start %= len(dest)
        size = min(len(source), len(dest)-start)
        dest[start:start+size] += source[:size]
        start = 0
        source = source[size:]


def room(send, channel):
    # Independent, damped impulse responses for a diffuse stereo return.
    t = np.arange(RATE) / RATE
    ir = np.random.default_rng(1997+channel).standard_normal(RATE)*exp(-t*6.7)
    ir = filtered(ir, [260, 5200], "bandpass")
    ir[:int(.021*RATE)] = 0
    ir *= .47/np.sqrt(np.sum(ir**2))
    return signal.oaconvolve(send, ir.astype("f"))


def chamber(send, channel):
    """Stereo chamber with separate early reflections and a darker late tail."""
    t = np.arange(int(2.3 * RATE)) / RATE
    taps = [
        [(.013, .33), (.026, -.21), (.043, .23), (.059, .18), (.107, -.1)],
        [(.017, .26), (.023, .24), (.038, -.21), (.064, .19), (.092, .14)],
    ]
    reflections = np.zeros(len(t))
    for delay, level in taps[channel]:
        reflections[round(RATE * delay)] = level
    early = filtered(reflections, [145, 6800], "bandpass")
    noise = np.random.default_rng(112 + channel).standard_normal(len(t))
    age = np.maximum(t - .031, 0)
    bloom = 1 - exp(-age / .018)
    low = filtered(noise, [210, 2200], "bandpass") * exp(-age * 4.0)
    high = .75 * filtered(noise, [2200, 6800], "bandpass") * exp(-age * 7.5)
    tail = bloom * (low + high)
    tail *= .70 / np.linalg.norm(tail)
    ir = (.82 * early + tail).astype("f")
    return signal.oaconvolve(send, ir)


def mix(score, parts, *, stems=None, chamber_level=None):
    """Mix notes or pre-rendered mono tracks, keyed by part name, at RATE Hz."""
    beat = RATE * 60 / score["bpm"]
    frames = round(beat * 4 * score["bars"])
    stereo = np.zeros((2, frames), dtype="f")
    send = np.zeros(frames, dtype="f")
    echo = np.zeros(frames, dtype="f")

    @lru_cache(maxsize=96)
    def hit(key, seed):
        return drum(key, seed)

    for part in parts:
        track = part.settings
        buf = np.zeros(frames, dtype="f")
        if stems is not None and part.name in stems:
            wrap_add(buf, stems[part.name], 0)
        else:
            for i, n in enumerate(part.notes):
                if part.instrument == "drums":
                    sound = hit(n.pitch, i % 6)
                else:
                    sound = pitched(part.instrument, n.pitch, n.duration_beats*60/score["bpm"], n.velocity)
                wrap_add(buf, sound*(n.velocity/100)**1.45, round(beat*n.start_beat))
        buf *= 10**(track.get("db", 0)/20)
        angle = (1+track.get("pan", 0))*np.pi/4
        stereo[0] += buf*np.cos(angle)
        stereo[1] += buf*np.sin(angle)
        send += buf*track.get("space", 0)
        echo += buf*track.get("delay", 0)

    if echo.any():
        echo = filtered(echo, [300, 4300], "bandpass").astype("f")
        for repeat, level in enumerate((.55, .32, .16, .08), start=1):
            stereo[repeat % 2] += np.roll(echo, round(repeat*.75*beat))*level
        send += .3*echo
    if send.any():
        for channel in range(2):
            if chamber_level is None:
                wrap_add(stereo[channel], room(send, channel), 0)
            elif chamber_level:
                wrap_add(stereo[channel], chamber(send, channel)*chamber_level, 0)
    # Fixed mix gain so fader moves remain audible even on a solo track.
    return .94*np.tanh(1.36*stereo)


def wav_bytes(samples):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setparams((2, 2, RATE, 0, "NONE", ""))
        out.writeframes((samples.T*32767).astype("<i2").tobytes())
    return buffer.getvalue()


def write_wav(path, samples):
    from pathlib import Path

    Path(path).write_bytes(wav_bytes(samples))
