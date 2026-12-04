#!/usr/bin/env python3
"""Synthesize suave neural voiceover + stereo 84 BPM jazzy lo-fi chillhop soundtrack with ducking."""

import json
import math
import os
import subprocess
import sys
import time
import venv
import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 44100
BPM = 84.0
BEAT_SEC = 60.0 / BPM
BAR_SEC = BEAT_SEC * 4.0


def ensure_edge_tts_binary(repo_root: Path) -> Path | None:
    """Return an `edge-tts` CLI path (reusing scratch/cache venv or creating one if online)."""
    candidates = [
        Path(os.environ.get("EDGE_TTS_BIN", "")) if os.environ.get("EDGE_TTS_BIN") else None,
        repo_root / ".cache" / "promo-tts-venv" / "bin" / "edge-tts",
    ]
    # Also check sibling scratch venv if present
    for p in candidates:
        if p and p.is_file():
            return p

    cache_venv = repo_root / ".cache" / "promo-tts-venv"
    edge_bin = cache_venv / "bin" / "edge-tts"
    try:
        if not cache_venv.exists():
            cache_venv.parent.mkdir(parents=True, exist_ok=True)
            venv.create(str(cache_venv), with_pip=True)
        subprocess.run(
            [str(cache_venv / "bin" / "pip"), "install", "-q", "edge-tts"],
            check=True,
            timeout=45,
        )
        if edge_bin.is_file():
            return edge_bin
    except Exception as exc:
        print(f"[promo-audio] edge-tts unavailable ({exc}); falling back to macOS Daniel voice.")
    return None


def synthesize_voice_clip(
    scene_id: str,
    text: str,
    work_dir: Path,
    edge_bin: Path | None,
    voice_name: str,
) -> np.ndarray:
    """Synthesize a single voiceover line and return stereo float32 PCM at 44.1 kHz."""
    raw_media = work_dir / f"{scene_id}_vo_raw"
    wav_path = work_dir / f"{scene_id}_vo.wav"

    used_neural = False
    if edge_bin is not None:
        mp3_path = raw_media.with_suffix(".mp3")
        for attempt in range(4):
            try:
                if attempt > 0:
                    time.sleep(0.8 * attempt)
                subprocess.run(
                    [
                        str(edge_bin),
                        "--voice",
                        voice_name,
                        "--rate=-1%",
                        "--pitch=-2Hz",
                        "--text",
                        text,
                        "--write-media",
                        str(mp3_path),
                    ],
                    check=True,
                    timeout=35,
                )
                if mp3_path.exists() and mp3_path.stat().st_size > 1024:
                    subprocess.run(
                        [
                            "afconvert",
                            "-f",
                            "WAVE",
                            "-d",
                            f"LEI16@{SAMPLE_RATE}",
                            "-c",
                            "2",
                            str(mp3_path),
                            str(wav_path),
                        ],
                        check=True,
                    )
                    used_neural = True
                    time.sleep(0.35)
                    break
            except Exception as exc:
                print(
                    f"[promo-audio] Neural TTS attempt {attempt + 1}/4 on {scene_id}: {exc}"
                )

    if not used_neural:
        aiff_path = raw_media.with_suffix(".aiff")
        subprocess.run(["say", "-v", "Daniel", "-r", "174", "-o", str(aiff_path), text], check=True)
        subprocess.run(
            [
                "afconvert",
                "-f",
                "WAVE",
                "-d",
                f"LEI16@{SAMPLE_RATE}",
                "-c",
                "2",
                str(aiff_path),
                str(wav_path),
            ],
            check=True,
        )

    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.readframes(wf.getnframes())
        pcm = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        pcm = pcm.reshape(-1, 2)

    # Trim leading/trailing near-silence for tight scene timing
    energy = np.max(np.abs(pcm), axis=1)
    idx = np.where(energy > 0.006)[0]
    if idx.size > 0:
        start = max(0, int(idx[0]) - int(0.04 * SAMPLE_RATE))
        end = min(pcm.shape[0], int(idx[-1]) + int(0.08 * SAMPLE_RATE))
        pcm = pcm[start:end]

    # Subtle warm broadcast saturation + peak normalization to -2.2 dBFS
    peak = float(np.max(np.abs(pcm))) if pcm.size else 0.0
    if peak > 1e-4:
        pcm = pcm / peak
        pcm = np.tanh(pcm * 1.28) / math.tanh(1.28) * 0.78

    # Gentle 15ms fade-in/out to prevent clicks
    fade_len = min(int(0.015 * SAMPLE_RATE), pcm.shape[0] // 4)
    if fade_len > 1:
        ramp = np.linspace(0.0, 1.0, fade_len, dtype=np.float32)[:, None]
        pcm[:fade_len] *= ramp
        pcm[-fade_len:] *= ramp[::-1]

    return pcm


def one_pole_lowpass(stereo: np.ndarray, cutoff_hz: float) -> np.ndarray:
    """Apply a warm, zero-phase windowed-sinc low-pass filter in vectorized NumPy."""
    num_taps = 65
    fc = cutoff_hz / SAMPLE_RATE
    n = np.arange(num_taps, dtype=np.float32) - (num_taps - 1) / 2.0
    kernel = np.sinc(2.0 * fc * n) * np.hanning(num_taps).astype(np.float32)
    kernel /= np.sum(kernel)
    out = np.empty_like(stereo)
    out[:, 0] = np.convolve(stereo[:, 0], kernel, mode="same")
    out[:, 1] = np.convolve(stereo[:, 1], kernel, mode="same")
    return out


def midi_to_hz(midi_note: float) -> float:
    """Convert MIDI note number to frequency in Hz."""
    return 440.0 * (2.0 ** ((midi_note - 69.0) / 12.0))


def synthesize_lofi_beat(total_samples: int) -> np.ndarray:
    """Generate a cozy 84 BPM stereo jazzy lo-fi chillhop track (Rhodes + sub-bass + boom-bap)."""
    rng = np.random.default_rng(42)
    mix = np.zeros((total_samples, 2), dtype=np.float32)
    total_sec = total_samples / SAMPLE_RATE

    # 4-bar jazzy progression: Fmaj9 -> Em7 -> Dm9 -> Bbmaj9/C
    chords = [
        {"bass": 41, "notes": [53, 57, 60, 64, 67]},  # Fmaj9  (F2 | F3 A3 C4 E4 G4)
        {"bass": 40, "notes": [52, 55, 59, 62, 66]},  # Em9    (E2 | E3 G3 B3 D4 F#4)
        {"bass": 38, "notes": [50, 53, 57, 60, 64]},  # Dm9    (D2 | D3 F3 A3 C4 E4)
        {"bass": 36, "notes": [50, 53, 57, 62, 65]},  # Bbmaj7/C (C2 | D3 F3 A3 D4 F4)
    ]

    num_bars = int(math.ceil(total_sec / BAR_SEC)) + 1

    # 1. Warm Rhodes Electric Piano + Sub-Bass
    rhodes_bus = np.zeros((total_samples, 2), dtype=np.float32)
    bass_bus = np.zeros((total_samples, 2), dtype=np.float32)

    for bar in range(num_bars):
        chord = chords[bar % len(chords)]
        bar_start_sec = bar * BAR_SEC

        # Main chord hit on beat 1 + gentle anticipation chord re-voicing on beat 3.5 (swung)
        chord_hits = [
            (bar_start_sec, BAR_SEC * 0.86, 1.0),
            (bar_start_sec + BEAT_SEC * 3.54, BEAT_SEC * 0.50, 0.52),
        ]
        for hit_sec, dur_sec, vel in chord_hits:
            for idx, midi_n in enumerate(chord["notes"]):
                note_start = int((hit_sec + idx * 0.022) * SAMPLE_RATE)
                note_len = int(dur_sec * SAMPLE_RATE)
                if note_start >= total_samples:
                    continue
                end = min(total_samples, note_start + note_len)
                n = end - note_start
                t = np.arange(n, dtype=np.float32) / SAMPLE_RATE

                freq = midi_to_hz(midi_n)
                # Subtle tape wow/flutter
                wow = 0.0014 * np.sin(2.0 * math.pi * 0.52 * (t + hit_sec))
                phase = 2.0 * math.pi * freq * (t + wow)

                # Rhodes body + soft 2nd harmonic + gentle bell tine on attack
                body = np.sin(phase) * np.exp(-t * 0.85)
                warm2 = 0.22 * np.sin(2.0 * phase) * np.exp(-t * 1.9)
                tine = 0.09 * np.sin(6.0 * phase) * np.exp(-t * 22.0)
                env_in = np.minimum(t / 0.014, 1.0)
                env_out = np.clip((dur_sec - t) / 0.12, 0.0, 1.0)
                tone = (body + warm2 + tine) * env_in * env_out * (0.14 * vel)

                # Stereo Rhodes autopan / tremolo
                pan_l = 0.72 + 0.22 * np.sin(2.0 * math.pi * 3.4 * (t + hit_sec))
                pan_r = 0.72 - 0.22 * np.sin(2.0 * math.pi * 3.4 * (t + hit_sec))
                rhodes_bus[note_start:end, 0] += tone * pan_l
                rhodes_bus[note_start:end, 1] += tone * pan_r

        # Warm Sub-Bass pattern (Beat 1 long + Beat 2.58 swung + Beat 3.5 octave/fifth)
        bass_notes = [
            (0.0, BEAT_SEC * 2.35, chord["bass"], 1.0),
            (BEAT_SEC * 2.56, BEAT_SEC * 0.9, chord["bass"], 0.72),
            (BEAT_SEC * 3.54, BEAT_SEC * 0.45, chord["bass"] + 7, 0.58),
        ]
        for b_off, b_dur, b_midi, b_vel in bass_notes:
            bs = int((bar_start_sec + b_off) * SAMPLE_RATE)
            if bs >= total_samples:
                continue
            be = min(total_samples, bs + int(b_dur * SAMPLE_RATE))
            n = be - bs
            t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
            bfreq = midi_to_hz(b_midi)
            env = np.minimum(t / 0.018, 1.0) * np.exp(-t * 1.45) * np.clip((b_dur - t) / 0.06, 0.0, 1.0)
            sub = (np.sin(2.0 * math.pi * bfreq * t) + 0.25 * np.sin(4.0 * math.pi * bfreq * t)) * env * (0.28 * b_vel)
            bass_bus[bs:be, 0] += sub
            bass_bus[bs:be, 1] += sub

    # Warm low-pass on Rhodes for mellow dusty tape tone
    rhodes_bus = one_pole_lowpass(rhodes_bus, cutoff_hz=1750.0)
    mix += rhodes_bus + bass_bus

    # 2. Swung Boom-Bap Lo-Fi Drum Kit
    # Pre-synthesize crisp one-shots
    kick_len = int(0.24 * SAMPLE_RATE)
    kt = np.arange(kick_len, dtype=np.float32) / SAMPLE_RATE
    # Pitch drop 132 Hz -> 46 Hz
    k_phase = 2.0 * math.pi * (46.0 * kt + (86.0 / 34.0) * (1.0 - np.exp(-34.0 * kt)))
    kick_wave = np.tanh(np.sin(k_phase) * np.exp(-kt * 11.5) * 1.8) * 0.48

    snare_len = int(0.19 * SAMPLE_RATE)
    st = np.arange(snare_len, dtype=np.float32) / SAMPLE_RATE
    s_body = np.sin(2.0 * math.pi * 188.0 * st) * np.exp(-st * 28.0) * 0.55
    s_noise = rng.normal(0.0, 1.0, snare_len).astype(np.float32) * np.exp(-st * 21.0) * 0.45
    snare_stereo = np.column_stack([s_body + s_noise, s_body + np.roll(s_noise, 14)])
    snare_stereo = one_pole_lowpass(snare_stereo, cutoff_hz=2850.0) * 0.34

    hat_len = int(0.065 * SAMPLE_RATE)
    ht = np.arange(hat_len, dtype=np.float32) / SAMPLE_RATE
    hat_noise = rng.normal(0.0, 1.0, hat_len).astype(np.float32)
    # Simple high-pass difference for soft brushed hi-hat, then gentle roll-off
    hat_hp = np.diff(hat_noise, prepend=0.0) * np.exp(-ht * 58.0) * 0.11

    swing = 0.08 * BEAT_SEC  # laid-back J-Dilla pocket
    for bar in range(num_bars):
        base = bar * BAR_SEC
        # Kicks: 1, 1.75 ghost, 2.5 (swung), 3.25
        kick_times = [
            (0.0, 1.0),
            (BEAT_SEC * 1.54, 0.42),
            (BEAT_SEC * 2.5 + swing * 0.6, 0.88),
        ]
        if bar % 2 == 1:
            kick_times.append((BEAT_SEC * 3.54, 0.52))
        for off, vel in kick_times:
            ks = int((base + off) * SAMPLE_RATE)
            if ks >= total_samples:
                continue
            ke = min(total_samples, ks + kick_len)
            seg = kick_wave[: ke - ks] * vel
            mix[ks:ke, 0] += seg
            mix[ks:ke, 1] += seg

        # Snares on beat 2 and beat 4 (with tiny 9ms laid-back pocket)
        for s_beat, vel in [(BEAT_SEC * 1.0 + 0.009, 0.92), (BEAT_SEC * 3.0 + 0.011, 1.0)]:
            ss = int((base + s_beat) * SAMPLE_RATE)
            if ss >= total_samples:
                continue
            se = min(total_samples, ss + snare_len)
            mix[ss:se] += snare_stereo[: se - ss] * vel

        # 8th-note brushed hi-hats with swing on off-beats
        for eighth in range(8):
            is_off = eighth % 2 == 1
            h_sec = base + eighth * (BEAT_SEC * 0.5) + (swing if is_off else 0.0)
            hs = int(h_sec * SAMPLE_RATE)
            if hs >= total_samples:
                continue
            he = min(total_samples, hs + hat_len)
            vel = 0.52 if is_off else 0.85
            h_seg = hat_hp[: he - hs] * vel
            mix[hs:he, 0] += h_seg * 0.92
            mix[hs:he, 1] += h_seg * 1.08

    # 3. Subtle cozy vinyl crackle & warm room air
    vinyl = rng.normal(0.0, 0.0022, (total_samples, 2)).astype(np.float32)
    sparks = (rng.random(total_samples) > 0.99945).astype(np.float32) * rng.uniform(
        0.008, 0.022, total_samples
    ).astype(np.float32)
    vinyl[:, 0] += sparks
    vinyl[:, 1] += np.roll(sparks, 7)
    vinyl = one_pole_lowpass(vinyl, cutoff_hz=3600.0)
    mix += vinyl

    # Soft master tape glue on instrumental bus
    peak = float(np.max(np.abs(mix)))
    if peak > 1e-4:
        mix = np.tanh((mix / peak) * 1.35) / math.tanh(1.35)
    return mix


def build_ducking_envelope(vo_track: np.ndarray) -> np.ndarray:
    """Compute smooth sidechain ducking gain for the lo-fi bed based on voiceover activity."""
    vo_mono = np.max(np.abs(vo_track), axis=1)
    # Downsample to 200 Hz control rate for fast, butter-smooth attack/release smoothing
    step = SAMPLE_RATE // 200
    n_blocks = int(math.ceil(vo_mono.shape[0] / step))
    padded = np.pad(vo_mono, (0, n_blocks * step - vo_mono.shape[0]))
    block_env = np.max(padded.reshape(n_blocks, step), axis=1)

    # Music sits at 0.30 (-10.5 dB) during intro/pauses/outro, ducks to 0.125 (-18 dB) under voice
    idle_gain = 0.30
    ducked_gain = 0.125
    target = np.where(block_env > 0.015, ducked_gain, idle_gain).astype(np.float32)

    smoothed = np.empty_like(target)
    g = idle_gain
    attack_coeff = 0.28   # ~140ms smooth duck down
    release_coeff = 0.045  # ~550ms musical swell back up between sentences
    for i in range(n_blocks):
        t_val = target[i]
        if t_val < g:
            g += attack_coeff * (t_val - g)
        else:
            g += release_coeff * (t_val - g)
        smoothed[i] = g

    # Interpolate back to sample rate
    x_blocks = np.linspace(0, vo_mono.shape[0] - 1, n_blocks, dtype=np.float32)
    x_full = np.arange(vo_mono.shape[0], dtype=np.float32)
    return np.interp(x_full, x_blocks, smoothed).astype(np.float32)


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: produce_lofi_audio_mix.py <audio_spec.json>", file=sys.stderr)
        sys.exit(1)

    spec_path = Path(sys.argv[1]).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    repo_root = Path(spec["repoRoot"]).resolve()
    work_dir = Path(spec["workDir"]).resolve()
    voice_name = spec.get("voice", "en-US-AndrewMultilingualNeural")
    output_m4a = Path(spec["outputM4a"]).resolve()
    output_timeline = Path(spec["outputTimeline"]).resolve()

    edge_bin = ensure_edge_tts_binary(repo_root)
    if edge_bin:
        print(f"[promo-audio] Using suave neural voice: {voice_name}")

    clips: list[np.ndarray] = []
    scene_durations: list[float] = []
    lead_ins: list[float] = []

    for idx, scene in enumerate(spec["scenes"]):
        pcm = synthesize_voice_clip(scene["id"], scene["text"], work_dir, edge_bin, voice_name)
        vo_sec = pcm.shape[0] / SAMPLE_RATE
        # Scene 1 gets a 1.15s lo-fi beat intro groove; Scene 7 gets a 2.1s lo-fi outro tail
        lead_in = 1.15 if idx == 0 else 0.22
        tail_pad = float(scene.get("padSeconds", 0.75))
        if idx == len(spec["scenes"]) - 1:
            tail_pad = max(tail_pad, 2.1)
        total_scene_sec = lead_in + vo_sec + tail_pad

        clips.append(pcm)
        lead_ins.append(lead_in)
        scene_durations.append(round(total_scene_sec, 4))

    total_sec = sum(scene_durations)
    total_samples = int(round(total_sec * SAMPLE_RATE))

    # Place voiceover clips onto master timeline
    vo_master = np.zeros((total_samples, 2), dtype=np.float32)
    cursor_sec = 0.0
    for idx, pcm in enumerate(clips):
        start_idx = int(round((cursor_sec + lead_ins[idx]) * SAMPLE_RATE))
        end_idx = min(total_samples, start_idx + pcm.shape[0])
        vo_master[start_idx:end_idx] += pcm[: end_idx - start_idx]
        cursor_sec += scene_durations[idx]

    print(f"[promo-audio] Synthesizing 84 BPM jazzy lo-fi chillhop beat ({total_sec:.1f}s)...")
    lofi_bed = synthesize_lofi_beat(total_samples)
    duck_gain = build_ducking_envelope(vo_master)

    # Smooth 0.6s music fade-in and 1.8s cozy music fade-out
    in_samples = min(int(0.6 * SAMPLE_RATE), total_samples // 4)
    out_samples = min(int(1.8 * SAMPLE_RATE), total_samples // 4)
    if in_samples > 1:
        duck_gain[:in_samples] *= np.linspace(0.0, 1.0, in_samples, dtype=np.float32)
    if out_samples > 1:
        duck_gain[-out_samples:] *= np.linspace(1.0, 0.0, out_samples, dtype=np.float32)

    final_mix = vo_master * 0.92 + lofi_bed * duck_gain[:, None]
    # Transparent master brickwall safety limiter at -0.8 dBFS
    peak = float(np.max(np.abs(final_mix)))
    if peak > 0.91:
        final_mix = np.tanh(final_mix / peak * 1.15) / math.tanh(1.15) * 0.91

    master_wav = work_dir / "master_mix.wav"
    pcm16 = np.clip(final_mix * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(master_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm16.tobytes())

    subprocess.run(
        ["afconvert", "-f", "m4af", "-d", "aac", "-b", "192000", str(master_wav), str(output_m4a)],
        check=True,
    )

    output_timeline.write_text(
        json.dumps({"sceneDurations": scene_durations, "totalSeconds": total_sec}, indent=2),
        encoding="utf-8",
    )
    print(f"[promo-audio] Master mix ready: {output_m4a} ({total_sec:.1f}s)")


if __name__ == "__main__":
    main()
