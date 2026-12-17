import os, sys, time, glob, shutil, subprocess, json

BASE = r'C:\Users\Fischer\Desktop\键盘听诗演示'
URL = 'file:///' + BASE.replace('\\', '/') + '/index.html?demo=1'
VID_DIR = r'C:\Users\Fischer\.gemini\antigravity\scratch\xhs_poem_project\rec_v2'
RAW_WEBM = os.path.join(VID_DIR, 'raw.webm')
LOG_JSON = os.path.join(VID_DIR, 'timing.json')
if os.path.exists(VID_DIR):
    shutil.rmtree(VID_DIR, ignore_errors=True)
os.makedirs(VID_DIR, exist_ok=True)

from playwright.sync_api import sync_playwright

events = []
t0 = time.perf_counter()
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
    t_page_created = time.perf_counter() - t0
    errs = []

    def on_console(m):
        if m.text.startswith('[DEMO]'):
            events.append({'wall': round(time.perf_counter() - t0, 3), 'msg': m.text})

    page.on('console', on_console)
    page.on('pageerror', lambda e: errs.append(str(e)))
    page.goto(URL, wait_until='load')
    print('page loaded at', round(time.perf_counter() - t0, 2), flush=True)
    done = False
    while time.perf_counter() - t0 < 160:
        time.sleep(0.5)
        try:
            done = page.evaluate('() => !!window.__DEMO_DONE')
        except Exception:
            done = False
        if done:
            break
    time.sleep(1.0)
    context.close()
    t_closed = round(time.perf_counter() - t0, 3)
    browser.close()

print('done:', done, 'closed at', t_closed, 'errs:', errs)
for e in events:
    print(' event', e)

vids = glob.glob(os.path.join(VID_DIR, '*.webm'))
print('videos:', vids)
if not vids:
    raise SystemExit('NO VIDEO')
os.replace(vids[0], RAW_WEBM)
dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', RAW_WEBM], capture_output=True, text=True).stdout.strip())
info = {
    't_page_created': round(t_page_created, 3),
    't_closed': t_closed,
    'video_duration': dur,
    'events': events,
    'errors': errs,
}
with open(LOG_JSON, 'w', encoding='utf-8') as f:
    json.dump(info, f, ensure_ascii=False, indent=2)
print('RAW WEBM:', RAW_WEBM, 'dur:', dur)
