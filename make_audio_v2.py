import os, sys, json, wave, subprocess, math
from fractions import Fraction
import numpy as np
from scipy.signal import butter, sosfilt, resample_poly

BASE = r'C:\Users\Fischer\Desktop\键盘听诗演示'
VOICE_DIR = os.path.join(BASE, 'assets', 'voice')
SCHED = json.load(open(os.path.join(BASE, 'demo_schedule.json'), encoding='utf-8'))
TIMING = json.load(open(r'C:\Users\Fischer\.gemini\antigravity\scratch\xhs_poem_project\rec_v2\timing.json', encoding='utf-8'))
RAW_WEBM = r'C:\Users\Fischer\.gemini\antigravity\scratch\xhs_poem_project\rec_v2\raw.webm'
OUT_MP4 = os.path.join(BASE, 'demo.mp4')
OUT_WAV = r'C:\Users\Fischer\.gemini\antigravity\scratch\xhs_poem_project\final_mix.wav'

SR = 48000
VDUR = float(TIMING['video_duration'])
# Resolve page->video offset
t_create = TIMING['t_page_created']
t_closed = TIMING['t_closed']
ev = {e['msg'].split('@')[0].strip(): e['wall'] for e in TIMING['events']}
start_wall = [e['wall'] for e in TIMING['events'] if e['msg'].strip() == '[DEMO] start @0'][0]
# video ends when context.close() flushes; its start wall time = t_closed - video_duration
video_start_wall = t_closed - VDUR
LEAD = max(0.0, start_wall - video_start_wall)
demo_len = SCHED['outroDur'] / 1000.0 + sum(s['dur'] / 1000.0 for s in SCHED['steps'])
print(f'video_start_wall={video_start_wall:.3f}s start_wall={start_wall:.3f}s LEAD={LEAD:.3f}s')

print(f'video dur={VDUR:.2f}s, demo_len={demo_len:.2f}s, lead={LEAD:.2f}s')

# Build step start times in video timeline (seconds)
step_starts = []
acc = LEAD
for s in SCHED['steps']:
    step_starts.append(acc)
    acc += s['dur'] / 1000.0
outro_start = acc
total_dur = max(VDUR, outro_start + SCHED['outroDur'] / 1000.0)
N = int(round((VDUR) * SR))  # match video exact length
print('step starts:', [round(x, 2) for x in step_starts], 'outro:', round(outro_start, 2), 'total N/s:', N / SR)

t = np.arange(N) / SR
mix = np.zeros((N, 2), dtype=np.float32)

def decode_mp3(path):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'], capture_output=True)
    return np.frombuffer(r.stdout, dtype=np.float32).copy()

def decode_wav16(path):
    with wave.open(path, 'rb') as w:
        sr = w.getframerate()
        d = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    if sr != SR:
        fr = Fraction(SR, sr).limit_denominator(20)
        d = resample_poly(d, fr.numerator, fr.denominator).astype(np.float32)
    return d

def add_at(buf, sig, t_sec, gain=1.0):
    i0 = int(round(t_sec * SR))
    if i0 >= N or i0 + len(sig) <= 0: return
    s0 = max(0, -i0); i0 = max(0, i0)
    n = min(len(sig) - s0, N - i0)
    if buf.ndim == 2 and sig.ndim == 1:
        buf[i0:i0+n, 0] += sig[s0:s0+n] * gain
        buf[i0:i0+n, 1] += sig[s0:s0+n] * gain
    else:
        buf[i0:i0+n] += sig[s0:s0+n] * gain

def fade(sig, fin=0.008, fout=0.02):
    ni = int(fin * SR); no = int(fout * SR)
    if len(sig) > ni + no:
        sig[:ni] *= np.linspace(0, 1, ni)
        sig[-no:] *= np.linspace(1, 0, no)
    return sig

# ---------- 1. Narration + keyboard intervals for ducking ----------
duck = np.zeros(N, dtype=np.float32)
voice_gain = 0.98
key_gain = 0.95
print('--- placing voices ---')
for s in SCHED['steps']:
    idx = s['step']
    v = SCHED['meta']['stepMeta'][idx]['voice']
    clip = decode_mp3(os.path.join(VOICE_DIR, v['name'] + '.mp3'))
    clip = fade(clip, 0.01, 0.02)
    t_place = step_starts[idx] + v['at'] / 1000.0
    add_at(mix, clip, t_place, voice_gain)
    a = int(t_place * SR); b = min(N, int((t_place + len(clip) / SR) * SR))
    duck[a:b] = 1.0
    print(f'  step {idx} voice at {t_place:.2f}s len {len(clip)/SR:.2f}s')

outro_v = decode_mp3(os.path.join(VOICE_DIR, 'outro.mp3'))
outro_v = fade(outro_v, 0.01, 0.02)
outro_v_place = outro_start + SCHED['meta']['voiceLead']
add_at(mix, outro_v, outro_v_place, voice_gain)
a = int(outro_v_place * SR); b = min(N, int((outro_v_place + len(outro_v) / SR) * SR))
duck[a:b] = 1.0

print('--- placing keyboard slices ---')
wav_src = decode_wav16(os.path.join(BASE, 'assets', 'keyboard_28s.wav'))
# keyboard was decoded at 16k and resampled to 48k; need original 16k for accurate slicing -> decode raw 16k
with wave.open(os.path.join(BASE, 'assets', 'keyboard_28s.wav'), 'rb') as w:
    sr16 = w.getframerate()
    kb16 = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0

for s in SCHED['steps']:
    if 'audio' not in s: continue
    idx = s['step']
    a_cfg = s['audio']
    play_sec = a_cfg['dur'] / 1000.0  # JS schedule uses milliseconds
    s0 = int(round(a_cfg['from'] * sr16))
    n_src = int(round(play_sec * a_cfg['rate'] * sr16))
    seg = kb16[s0:s0 + n_src].copy()
    if a_cfg['rate'] != 1.0:
        fr = Fraction(1.0 / a_cfg['rate']).limit_denominator(50)
        seg = resample_poly(seg, fr.numerator, fr.denominator).astype(np.float32)
    if sr16 != SR:
        fr = Fraction(SR, sr16).limit_denominator(20)
        seg = resample_poly(seg, fr.numerator, fr.denominator).astype(np.float32)
    peak = float(np.max(np.abs(seg))) or 1.0
    seg = seg / peak * 0.9
    seg = fade(seg, 0.005, 0.08)
    t_place = step_starts[idx] + a_cfg['at'] / 1000.0
    add_at(mix, seg, t_place, key_gain)
    a = int(t_place * SR); b = min(N, int((t_place + len(seg) / SR) * SR))
    duck[a:b] = np.maximum(duck[a:b], 0.85)
    print(f'  step {idx} keys at {t_place:.2f}s len {len(seg)/SR:.2f}s (src {a_cfg["from"]}s rate {a_cfg["rate"]})')

# smooth duck envelope (attack 60ms, release 250ms)
k_att = int(0.06 * SR); k_rel = int(0.25 * SR)
duck_s = duck.copy()
for shift in range(1, k_att, 48):
    duck_s[shift:] = np.maximum(duck_s[shift:], duck[:-shift] * 0.94)
for shift in range(1, k_rel, 48):
    duck_s[shift:] = np.maximum(duck_s[shift:], duck[:-shift] * 0.96)
duck_s = np.convolve(duck_s, np.ones(960) / 960, mode='same').astype(np.float32)

# ---------- 2. Tense soundtrack bed ----------
# section intensity curve (per step): [bed, pulse, tick]
intens = {
    0: (0.36, 0.42, 0.35),
    1: (0.52, 0.60, 0.50),
    2: (0.56, 0.66, 0.55),
    3: (0.58, 0.70, 0.58),
    4: (0.88, 0.86, 0.80),
    5: (0.66, 0.66, 0.58),
    6: (0.56, 0.62, 0.52),
    7: (0.46, 0.42, 0.35),
}
bed_curve = np.full(N, 0.22, dtype=np.float32)
pulse_curve = np.zeros(N, dtype=np.float32)
tick_curve = np.zeros(N, dtype=np.float32)

# pre-step0 intro (0..step0): tension intro
i_s0 = int(step_starts[0] * SR)
bed_curve[:i_s0] = 0.26
pulse_curve[:i_s0] = 0.5
tick_curve[:i_s0] = 0.7

for idx in range(8):
    a = int(step_starts[idx] * SR)
    b = int((step_starts[idx + 1] if idx + 1 < 8 else outro_start) * SR)
    bld, pl, tk = intens[idx]
    bed_curve[a:b] = bld
    pulse_curve[a:b] = pl
    tick_curve[a:b] = tk
# smooth curves
def smooth(x, k):
    w = np.ones(k, dtype=np.float32) / k
    return np.convolve(x, w, mode='same').astype(np.float32)
bed_curve = smooth(bed_curve, int(0.25 * SR))
pulse_curve = smooth(pulse_curve, int(0.18 * SR))
tick_curve = smooth(tick_curve, int(0.12 * SR))

# Step 5 rising tension & Step 7 end riser
i5a = int(step_starts[5] * SR); i5b = int(step_starts[6] * SR)
rise5 = np.linspace(0, 0.28, i5b - i5a).astype(np.float32)
bed_curve[i5a:i5b] += rise5
pulse_curve[i5a:i5b] += np.linspace(0, 0.2, i5b - i5a).astype(np.float32)

# Riser 2.4s before step 8 (final reveal) and a shorter one before step 5
def add_riser(buf, t_end, dur=2.4, gain=0.4, f0=110, f1=520):
    n = int(dur * SR)
    tt = np.arange(n) / SR
    env = (tt / dur) ** 2.2
    sweep = np.sin(2 * np.pi * (f0 * tt + (f1 - f0) * tt**2 / (2 * dur)))
    # noise component shaped by highpass
    rng = np.random.default_rng(7)
    noise = rng.standard_normal(n).astype(np.float32)
    sos = butter(4, 1800, btype='highpass', fs=SR, output='sos')
    noise = sosfilt(sos, noise).astype(np.float32)
    sig = (0.55 * sweep + 0.45 * noise) * env * gain
    add_at(buf, sig.astype(np.float32), t_end - dur, 1.0)

# We need mono layer buffers
mono_bed = np.zeros(N, dtype=np.float32)
mono_pulse = np.zeros(N, dtype=np.float32)
mono_tick = np.zeros(N, dtype=np.float32)

# Drone: low detuned sines with slow LFO
lfo1 = 0.72 + 0.28 * np.sin(2 * np.pi * 0.11 * t + 0.4)
lfo2 = 0.7 + 0.3 * np.sin(2 * np.pi * 0.073 * t + 1.7)
drone = (0.42 * np.sin(2 * np.pi * 55.0 * t) +
         0.28 * np.sin(2 * np.pi * 55.35 * t + 0.6) +
         0.30 * np.sin(2 * np.pi * 82.41 * t + 0.2) * lfo2 +
         0.16 * np.sin(2 * np.pi * 110.0 * t) * lfo1 +
         0.12 * np.sin(2 * np.pi * 164.81 * t + 0.5) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.19 * t)))
# subtle dark-noise air
rng = np.random.default_rng(42)
air = rng.standard_normal(N).astype(np.float32)
sos_air = butter(2, [120, 420], btype='bandpass', fs=SR, output='sos')
air = sosfilt(sos_air, air).astype(np.float32) * 0.35
mono_bed = (drone * 0.34 + air) * bed_curve * (1.0 - 0.66 * duck_s)

# Heartbeat pulse (tempo 132 BPM = 0.4545s)
bpm = 132.0
beat = 60.0 / bpm
nb = int(VDUR / beat) + 2
for k in range(nb):
    tb = k * beat
    # accent every 4th beat
    acc = 1.0 if k % 4 == 0 else (0.58 if k % 2 == 1 else 0.78)
    n_k = int(0.24 * SR)
    tt = np.arange(n_k) / SR
    # kick sub sweep
    f_inst = 42 + 58 * np.exp(-tt * 28)
    ph = 2 * np.pi * np.cumsum(f_inst) / SR
    kick = np.sin(ph) * np.exp(-tt * 11.5) * acc
    i0 = int(tb * SR)
    if i0 < N:
        n = min(n_k, N - i0)
        g = float(pulse_curve[i0])
        mono_pulse[i0:i0+n] += kick[:n].astype(np.float32) * g * 0.62 * (1.0 - 0.55 * duck_s[i0])
    # off-beat double thump (heartbeat feel) at +0.14s
    tb2 = tb + beat * 0.32
    i0 = int(tb2 * SR)
    if i0 < N:
        n = min(n_k, N - i0)
        kick2 = np.sin(2 * np.pi * np.cumsum(42 + 40 * np.exp(-tt * 32)) / SR) * np.exp(-tt * 16) * 0.38 * acc
        g = float(pulse_curve[i0])
        mono_pulse[i0:i0+n] += kick2[:n].astype(np.float32) * g * 0.62 * (1.0 - 0.55 * duck_s[i0])

# 8th-note ticking (hat-like)
n_tk = int(0.025 * SR)
tt = np.arange(n_tk) / SR
for k in range(int(VDUR / (beat / 2)) + 2):
    tt_abs = k * (beat / 2)
    i0 = int(tt_abs * SR)
    if i0 >= N: break
    g = float(tick_curve[i0]) * (1.0 - 0.6 * float(duck_s[i0]))
    if g < 0.03: continue
    rng2 = np.random.default_rng(1000 + k)
    click = rng2.standard_normal(n_tk).astype(np.float32)
    sos_t = butter(2, [3200, 6200], btype='bandpass', fs=SR, output='sos')
    click = sosfilt(sos_t, click).astype(np.float32) * np.exp(-tt * 170) * (1.0 if k % 2 == 0 else 0.65)
    n = min(n_tk, N - i0)
    mono_tick[i0:i0+n] += click[:n] * g * 0.35

# Riser into step 5 and step 8
riser_buf = np.zeros(N, dtype=np.float32)
add_riser(riser_buf, step_starts[5], dur=2.0, gain=0.36, f0=90, f1=440)
add_riser(riser_buf, step_starts[7], dur=2.4, gain=0.50, f0=100, f1=560)
add_riser(riser_buf, step_starts[8] if len(step_starts) > 8 else outro_start, dur=2.2, gain=0.38, f0=110, f1=460)

# Boom at step 8 reveal (and smaller at step 5)
def add_boom(buf, t_sec, gain=0.8):
    n = int(1.8 * SR)
    tt = np.arange(n) / SR
    f_inst = 34 + 48 * np.exp(-tt * 9)
    ph = 2 * np.pi * np.cumsum(f_inst) / SR
    sig = np.sin(ph) * np.exp(-tt * 3.4) + 0.35 * np.sin(ph * 2) * np.exp(-tt * 6)
    rngb = np.random.default_rng(99)
    nz = sosfilt(butter(2, 900, btype='lowpass', fs=SR, output='sos'), rngb.standard_normal(n)).astype(np.float32) * np.exp(-tt * 14) * 0.4
    sig = (sig + nz) * gain
    add_at(buf, sig.astype(np.float32), t_sec, 1.0)

boom_buf = np.zeros(N, dtype=np.float32)
add_boom(boom_buf, step_starts[5], gain=0.42)
add_boom(boom_buf, step_starts[7], gain=0.85)

# Warm resolution pad for step 8 + outro (D minor add9 -> shimmer)
i8 = int(step_starts[7] * SR)
pad_curve = np.zeros(N, dtype=np.float32)
pad_curve[i8:] = 0.75
pad_curve = smooth(pad_curve, int(0.6 * SR)) * (1.0 - 0.45 * duck_s)
# chord freqs: D3 146.83, A3 220, F4 349.23, C5 523.25, E5 659.25
pad = (0.38 * np.sin(2 * np.pi * 146.83 * t) +
       0.28 * np.sin(2 * np.pi * 220.0 * t + 0.5) +
       0.18 * np.sin(2 * np.pi * 349.23 * t + 1.0) +
       0.12 * np.sin(2 * np.pi * 523.25 * t + 0.2) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.25 * t)) +
       0.08 * np.sin(2 * np.pi * 659.25 * t + 0.8))
pad_layer = (pad * pad_curve * 0.24).astype(np.float32)

# combine bed layers to stereo (slight width via tiny delay on right)
mono_all = mono_bed + mono_pulse + mono_tick + riser_buf + boom_buf
# after step8, slightly reduce pulse & tick further handled by curves (pulse curve from step 7 stays 0.42? need set after outro)
# Set post-step8 curves already from loop? Loop only covered steps 0..7, so after outro_start it's default 0 (bed 0.22, pulse 0, tick 0) -> good gentle ambience, pad carries.
# Ensure fade out last 2.2s
fade_n = int(2.2 * SR)
fade_env = np.ones(N, dtype=np.float32)
fade_env[-fade_n:] = np.linspace(1, 0, fade_n) ** 1.6
mono_all = mono_all * fade_env
pad_layer = pad_layer * fade_env

# stereo: left/right slight Haas widen for bed, center for pulse/riser
delay = int(0.012 * SR)
left = mono_all + pad_layer
right = np.roll(mono_all, delay) * 0.94 + pad_layer
right[:delay] = mono_all[:delay] * 0.94 + pad_layer[:delay]
# avoid rolling pad/riser too much fine

mix[:, 0] += left.astype(np.float32)
mix[:, 1] += right.astype(np.float32)

# soft limiter & normalize
peak = float(np.max(np.abs(mix))) or 1.0
print('pre-limit peak:', round(peak, 3))
mix = np.tanh(mix / max(peak, 1.0) * 1.12) / np.tanh(1.12)
mix = mix * 0.94

# write 48k stereo wav
pcm = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
with wave.open(OUT_WAV, 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
print('wrote mix wav', OUT_WAV, os.path.getsize(OUT_WAV))

# ---------- 3. Mux high-quality H.264 mp4 ----------
cmd = ['ffmpeg', '-v', 'error', '-y',
       '-i', RAW_WEBM, '-i', OUT_WAV,
       '-map', '0:v:0', '-map', '1:a:0',
       '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p',
       '-r', '30', '-vf', 'scale=1920:1080:flags=lanczos',
       '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
       '-shortest', '-movflags', '+faststart', OUT_MP4]
subprocess.run(cmd, check=True)
p2 = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration,size,bit_rate',
                     '-show_entries', 'stream=codec_type,codec_name,width,height,sample_rate,channels',
                     '-of', 'default=noprint_wrappers=1', OUT_MP4], capture_output=True, text=True)
print(p2.stdout)
print('FINAL MB:', round(os.path.getsize(OUT_MP4) / 1e6, 2))
