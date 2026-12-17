import os, time, glob, shutil, subprocess, json

BASE = r'C:\Users\Fischer\Desktop\键盘听诗演示'
URL = 'file:///' + BASE.replace('\\', '/') + '/index.html?demo=1'
VID_DIR = r'C:\Users\Fischer\.gemini\antigravity\scratch\xhs_poem_project\rec_raw'
OUT_MP4 = os.path.join(BASE, 'demo.mp4')
if os.path.exists(VID_DIR):
    shutil.rmtree(VID_DIR, ignore_errors=True)
os.makedirs(VID_DIR, exist_ok=True)

from playwright.sync_api import sync_playwright

t0 = time.time()
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=[
        '--autoplay-policy=no-user-gesture-required',
        '--disable-features=CalculateNativeWinOcclusion',
    ])
    context = browser.new_context(
        viewport={'width': 1920, 'height': 1080},
        record_video_dir=VID_DIR,
        record_video_size={'width': 1920, 'height': 1080},
        device_scale_factor=1,
    )
    page = context.new_page()
    errs = []
    page.on('pageerror', lambda e: errs.append(str(e)))
    page.goto(URL, wait_until='load')
    print('started demo at', round(time.time() - t0, 1))
    # wait for demo done flag
    done = False
    for _ in range(120):
        time.sleep(1.0)
        try:
            done = page.evaluate('() => !!window.__DEMO_DONE')
        except Exception:
            done = False
        if done:
            break
    print('done:', done, 'elapsed:', round(time.time() - t0, 1), 'errs:', errs)
    time.sleep(1.0)
    # save page audio state for debug
    try:
        aud = page.evaluate('() => { const a=document.getElementById("audio"); return {cur:a.currentTime, rate:a.playbackRate, paused:a.paused, ready:a.readyState}; }')
        print('audio state:', aud)
    except Exception as e:
        print('audio state err:', e)
    context.close()
    browser.close()

vids = glob.glob(os.path.join(VID_DIR, '*.webm'))
print('recorded files:', vids)
if not vids:
    raise SystemExit('NO WEBM RECORDED')
webm = vids[0]
# Probe streams
probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,codec_name,duration', '-of', 'json', webm], capture_output=True, text=True)
print('probe raw:', probe.stdout)
info = json.loads(probe.stdout or '{}')
has_audio = any(s.get('codec_type') == 'audio' for s in info.get('streams', []))
print('has_audio:', has_audio)

# Convert to clean mp4
if has_audio:
    cmd = ['ffmpeg', '-v', 'error', '-y', '-i', webm,
           '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-r', '30',
           '-c:a', 'aac', '-b:a', '192k',
           '-movflags', '+faststart', OUT_MP4]
else:
    cmd = ['ffmpeg', '-v', 'error', '-y', '-i', webm,
           '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-r', '30',
           '-movflags', '+faststart', OUT_MP4]
subprocess.run(cmd, check=True)
print('WROTE', OUT_MP4, os.path.getsize(OUT_MP4))
probe2 = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration,size', '-show_entries', 'stream=codec_type,codec_name,width,height', '-of', 'default=noprint_wrappers=1', OUT_MP4], capture_output=True, text=True)
print(probe2.stdout)
