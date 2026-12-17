import os, sys, json, subprocess, re
import numpy as np
from scipy.signal import resample_poly

BASE = r'C:\Users\Fischer\Desktop\键盘听诗演示'
MP4 = os.path.join(BASE, 'demo.mp4')
WAV_SRC = os.path.join(BASE, 'assets', 'keyboard_28s.wav')
TMP_WAV = r'C:\Users\Fischer\.gemini\antigravity\scratch\xhs_poem_project\demo_audio.wav'
LEAD = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0

# get video duration
probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', MP4], capture_output=True, text=True)
vdur = float(probe.stdout.strip())
print('video dur:', vdur, 'lead:', LEAD)

# decode source wav as 16-bit mono via ffmpeg to stdout? just read wave
import wave
with wave.open(WAV_SRC, 'rb') as w:
    sr = w.getframerate()
    src = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0

step_durs = [8.0, 7.6, 7.4, 7.2, 10.2, 7.2, 7.6, 10.5]
starts = np.cumsum([0.0] + step_durs[:-1]).tolist()
outro_start = sum(step_durs)
# (step_idx, at_offset, from_sec, rate, play_dur)
events = [
    (0, 0.40, 0.0, 1.0, 6.20),
    (1, 0.30, 5.94, 1.0, 1.60),
    (2, 0.30, 6.28, 0.55, 2.50),
    (3, 0.30, 11.05, 0.55, 3.00),
    (7, 0.40, 14.25, 1.0, 8.50),
]

total_n = int(round(vdur * sr))
mix = np.zeros(total_n, dtype=np.float32)

for step, at, frm, rate, play_dur in events:
    wall_start = LEAD + starts[step] + at
    # amount of original audio consumed = play_dur * rate
    src_len = int(round(play_dur * rate * sr))
    s0 = int(round(frm * sr))
    seg = src[s0:s0 + src_len].copy()
    if rate != 1.0:
        # rate < 1 = slower playback (longer output). resample by factor 1/rate
        # e.g., rate=0.55 -> target len = len(seg)/0.55 -> resample_poly(seg, 100, 55)
        up = int(round(100 * rate))
        down = 100
        # simpler rational approx: rate=0.55 = 11/20 -> to play slower, upsample 20 downsample 11
        num = int(round(1 / rate))
        from fractions import Fraction
        fr = Fraction(1 / rate).limit_denominator(50)
        seg = resample_poly(seg, fr.numerator, fr.denominator).astype(np.float32)
    # normalize peak to ~0.85 and apply fade
    peak = float(np.max(np.abs(seg))) or 1.0
    seg = seg / peak * 0.86
    fade = int(0.008 * sr)
    if len(seg) > 2 * fade:
        seg[:fade] *= np.linspace(0, 1, fade)
        seg[-fade:] *= np.linspace(1, 0, fade)
    w0 = int(round(wall_start * sr))
    w1 = min(total_n, w0 + len(seg))
    if w1 > w0:
        mix[w0:w1] += seg[:w1 - w0]
        print(f'step {step}: placed {len(seg)/sr:.2f}s at video t={wall_start:.2f}s (src {frm:.2f}s, rate {rate})')

# soft clip
mix = np.clip(mix, -1.0, 1.0)
# write stereo wav
st = np.stack([mix, mix], axis=1)
pcm = (st * 32767).astype(np.int16)
with wave.open(TMP_WAV, 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())

# mux with video
out_mp4 = os.path.join(BASE, 'demo_muxed.mp4')
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', MP4, '-i', TMP_WAV,
                '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', out_mp4], check=True)
os.replace(out_mp4, MP4)
p2 = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration,size', '-show_entries', 'stream=codec_type,codec_name,width,height,sample_rate,channels', '-of', 'default=noprint_wrappers=1', MP4], capture_output=True, text=True)
print(p2.stdout)
print('OK ->', MP4, os.path.getsize(MP4))
