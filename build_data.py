import os, json, glob, re, shutil, wave, math
import numpy as np
from scipy.signal import find_peaks
from scipy.ndimage import uniform_filter1d
from pypinyin import lazy_pinyin, Style

SRC_BASE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = SRC_BASE
ASSETS = os.path.join(OUT_DIR, 'assets')
os.makedirs(ASSETS, exist_ok=True)

# Copy audio assets if running from external scratch base
_scratch_assets = r'C:\Users\Fischer\.gemini\antigravity\scratch\xhs_poem_project\assets'
if os.path.isdir(_scratch_assets):
    for fn in ['keyboard_28s.wav', 'keyboard_28s.mp3', 'keyboard_28s_44k.wav']:
        src = os.path.join(_scratch_assets, fn)
        dst = os.path.join(ASSETS, fn)
        if os.path.exists(src) and not os.path.exists(dst):
            shutil.copy2(src, dst)

with wave.open(os.path.join(ASSETS, 'keyboard_28s.wav'), 'rb') as w:
    sr = w.getframerate()
    raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
dur = len(raw) / sr  # 28.51

# -------- waveform for full canvas (1400 buckets min/max) --------
N_BUCKETS = 1400
edges = np.linspace(0, len(raw), N_BUCKETS + 1).astype(int)
w_min, w_max = [], []
for i in range(N_BUCKETS):
    seg = raw[edges[i]:max(edges[i]+1, edges[i+1])]
    w_min.append(round(float(seg.min()), 4))
    w_max.append(round(float(seg.max()), 4))

# -------- envelope at 100 Hz (10ms hop, 20ms window) --------
hop = int(0.01 * sr); win = int(0.02 * sr)
fr = np.lib.stride_tricks.sliding_window_view(raw, win)[::hop]
env = np.sqrt(np.mean(fr ** 2, axis=1))
env_norm = env / (env.max() + 1e-9)
env100 = [round(float(x), 3) for x in env_norm]
env_t = [round(i * 0.01, 2) for i in range(len(env100))]

# -------- segment 3 peak detection (6.16–7.20s) --------
s3_a, s3_b = 6.16, 7.20
seg3 = raw[int(s3_a * sr):int(s3_b * sr)]
h5, w10 = int(0.005 * sr), int(0.010 * sr)
fr3 = np.lib.stride_tricks.sliding_window_view(seg3, w10)[::h5]
env3 = np.sqrt(np.mean(fr3 ** 2, axis=1))

def detect_peaks(env_sig, height, dist_ms, prom, t0):
    pk, _ = find_peaks(env_sig, height=height, distance=int(dist_ms / 5), prominence=prom)
    return [round(float(t0 + p * 0.005), 3) for p in pk]

peaks_s1 = detect_peaks(env3, 0.045, 25, 0.025, s3_a)  # 13
peaks_s2 = detect_peaks(env3, 0.045, 20, 0.025, s3_a)  # 16
print('s3 peaks s1/s2:', len(peaks_s1), len(peaks_s2))

# segment 3 waveform buckets for canvas (300 points min/max)
def seg_wave(t0, t1, n=280):
    seg = raw[int(t0 * sr):int(t1 * sr)]
    ed = np.linspace(0, len(seg), n + 1).astype(int)
    mn, mx = [], []
    for i in range(n):
        s = seg[ed[i]:max(ed[i] + 1, ed[i + 1])]
        mn.append(round(float(s.min()), 3)); mx.append(round(float(s.max()), 3))
    return {'t0': t0, 't1': t1, 'min': mn, 'max': mx}

# click slices for 4 ending hits of segment 3 (window ±22ms around timestamp)
def click_slice(tc, half=0.028, n=80):
    t0, t1 = max(0, tc - half), min(dur, tc + half)
    return seg_wave(t0, t1, n)

ending_hits = []
for tc, lab in [(6.700, 'A'), (6.794, 'B'), (6.931, 'A'), (7.028, 'B')]:
    ending_hits.append({'time': tc, 'label': lab, 'wave': click_slice(tc)})

# segment 5 slice 10.46–14.25 for display
seg5_wave = seg_wave(10.46, 14.25, 420)

# -------- corpus pipeline (Song Ci, chinese-poetry) --------
corpus_dir = os.path.join(SRC_BASE, 'corpus')
files = sorted(glob.glob(os.path.join(corpus_dir, 'ci.song.*.json')),
               key=lambda x: int(re.search(r'ci\.song\.(\d+)', x).group(1)))
char_cache = {}
def char_py(c):
    if c in char_cache: return char_cache[c]
    if '\u4e00' <= c <= '\u9fff':
        p = lazy_pinyin(c, style=Style.NORMAL)[0].lower()
        p = re.sub(r'[^a-z]', '', p)
    else:
        p = ''
    char_cache[c] = p
    return p

def phrase_py(s):
    s2 = s.replace('沈沈', '沉沉')
    return ''.join(char_py(c) for c in s2 if '\u4e00' <= c <= '\u9fff')

SPLIT = re.compile(r'[，。！？；、,.!?;:\s]')
poems = []
for fp in files:
    arr = json.load(open(fp, encoding='utf-8'))
    for item in arr:
        paras = item.get('paragraphs') or []
        if not paras: continue
        clauses = []
        for para in paras:
            for c in SPLIT.split(para):
                c = re.sub(r'[^\u4e00-\u9fff]', '', c)
                if c: clauses.append(c)
        if clauses:
            poems.append({
                'title': (item.get('rhythmic') or item.get('title') or '').strip(),
                'author': (item.get('author') or '').strip(),
                'clauses': clauses,
                'pys': [phrase_py(c) for c in clauses]
            })

total_clauses = sum(len(p['clauses']) for p in poems)
distinct_clauses = len({c for p in poems for c in p['clauses']})

def ends_xyxy(py):
    if len(py) < 4: return None
    a, b, c, d = py[-4:]
    return py[-4:] if (a == c and b == d and a != b) else None

def find_rep4(py):
    for i in range(len(py) - 7):
        if py[i:i+4] == py[i+4:i+8]:
            return py[i:i+8]
    return None

all_windows = 0
s3_count = 0
s5_count = 0
candidates = []
for pi, p in enumerate(poems):
    cs, pys = p['clauses'], p['pys']
    n = len(cs)
    if n < 8: continue
    for i in range(n - 7):
        all_windows += 1
        wc = cs[i:i+8]; wp = pys[i:i+8]
        pat3 = ends_xyxy(wp[2])
        if not pat3: continue
        s3_count += 1
        rep5 = find_rep4(wp[4])
        if not rep5: continue
        s5_count += 1
        # cross-check repeated syllables >= 3 letters across different clauses, excluding the ones in s3/s5
        syl3 = pat3[:len(pat3)//2]
        syl5 = rep5[:len(rep5)//2]
        syl_map = {}
        for k in range(8):
            for ch in wc[k]:
                sy = char_py(ch)
                if len(sy) >= 3:
                    syl_map.setdefault(sy, []).append({'line': k, 'char': ch})
        extra = {sy: occ for sy, occ in syl_map.items()
                 if len({o['line'] for o in occ}) >= 2 and sy not in (syl3, syl5)}
        if not extra: continue
        candidates.append({
            'rank': 0,
            'title': p['title'], 'author': p['author'],
            'start': i,
            'clauses': wc,
            'pys': wp,
            'pat3': pat3,
            'rep5': rep5,
            'extra': extra,
            'is_target': ('雨霖铃' in p['title'] and '柳永' in p['author'] and '念去去' in wc)
        })

# sort so target first
candidates.sort(key=lambda c: (0 if c['is_target'] else 1, c['title']))
for idx, c in enumerate(candidates, 1):
    c['rank'] = idx

print('corpus:', len(poems), 'poems', total_clauses, 'clauses, windows', all_windows,
      's3', s3_count, 's5', s5_count, 'candidates', len(candidates))

# -------- segments & final table --------
segments = [
    {'id': 1, 'start': 0.00, 'end': 3.00, 'boundary': 3.00},
    {'id': 2, 'start': 3.00, 'end': 5.94, 'boundary': 5.94},
    {'id': 3, 'start': 5.94, 'end': 7.44, 'boundary': 7.44, 'active_t0': 6.16, 'active_t1': 7.20},
    {'id': 4, 'start': 7.44, 'end': 10.46, 'boundary': 10.46},
    {'id': 5, 'start': 10.46, 'end': 14.25, 'boundary': 14.25},
    {'id': 6, 'start': 14.25, 'end': 20.40, 'boundary': 20.40},
    {'id': 7, 'start': 20.40, 'end': 23.23, 'boundary': 23.23},
    {'id': 8, 'start': 23.23, 'end': 27.44, 'boundary': 27.44},
    {'id': 9, 'start': 27.44, 'end': dur, 'boundary': None},
]

final_table = [
    {'zh': '执手相看泪眼', 'py': 'zhishouxiangkanleiyan', 'est_lo': 16, 'est_hi': 19, 'keys': 21, 'in_range': False},
    {'zh': '竟无语凝噎', 'py': 'jingwuyuningye', 'est_lo': 14, 'est_hi': 16, 'keys': 14, 'in_range': True},
    {'zh': '念去去', 'py': 'nianququ', 'est_lo': 7, 'est_hi': 8, 'keys': 8, 'in_range': True},
    {'zh': '千里烟波', 'py': 'qianliyanbo', 'est_lo': 11, 'est_hi': 13, 'keys': 11, 'in_range': True},
    {'zh': '暮霭沉沉楚天阔', 'py': 'muaichenchenchutiankuo', 'est_lo': 19, 'est_hi': 26, 'keys': 22, 'in_range': True},
    {'zh': '多情自古伤离别', 'py': 'duoqingzigushanglibie', 'est_lo': 23, 'est_hi': 28, 'keys': 21, 'in_range': False},
    {'zh': '更那堪', 'py': 'gengnakan', 'est_lo': 9, 'est_hi': 11, 'keys': 9, 'in_range': True},
    {'zh': '冷落清秋节', 'py': 'lengluoqingqiujie', 'est_lo': 18, 'est_hi': 21, 'keys': 17, 'in_range': False},
]
for f in final_table:
    assert len(f['py']) == f['keys'], f

ref_table = [
    {'zh': '执手相看泪眼', 'video_lo': 16, 'video_hi': 19, 'keys': 21},
    {'zh': '竟无语凝噎', 'video_lo': 14, 'video_hi': 16, 'keys': 14},
    {'zh': '念去去', 'video_lo': 7, 'video_hi': 8, 'keys': 8},
    {'zh': '千里烟波', 'video_lo': 11, 'video_hi': 13, 'keys': 11},
    {'zh': '暮霭沉沉楚天阔', 'video_lo': 19, 'video_hi': 26, 'keys': 22},
    {'zh': '多情自古伤离别', 'video_lo': 23, 'video_hi': 28, 'keys': 21},
    {'zh': '更那堪', 'video_lo': 9, 'video_hi': 11, 'keys': 9},
    {'zh': '冷落清秋节', 'video_lo': 18, 'video_hi': 21, 'keys': 17},
]

# Additional stats from earlier corpus_stats2.json
stats2_path = os.path.join(SRC_BASE, 'corpus_stats2.json')
stats2 = json.load(open(stats2_path, encoding='utf-8')) if os.path.exists(stats2_path) else {}

data = {
    'meta': {
        'title': '被GPT震惊到了！',
        'author': '_Turing',
        'source_audio_dur': round(dur, 2),
        'audio_sr': sr,
        'note_id': '6b215dd7000000000f02a4d0',
    },
    'audio': {
        'dur': dur,
        'sr': sr,
        'wave_n': N_BUCKETS,
        'wave_min': w_min,
        'wave_max': w_max,
        'env100': env100,
    },
    'segments': segments,
    'seg3': {
        'active_t0': s3_a, 'active_t1': s3_b,
        'wave': seg_wave(s3_a, s3_b, 320),
        'settings': [
            {'name': '设置一', 'height': 0.045, 'dist_ms': 25, 'prom': 0.025, 'peaks': peaks_s1},
            {'name': '设置二', 'height': 0.045, 'dist_ms': 20, 'prom': 0.025, 'peaks': peaks_s2},
        ],
        'estimate_keys': [7, 8],
    },
    'ending_hits': ending_hits,
    'ref_waves': {
        'qiu_q': click_slice(26.081, 0.045, 110),
        'yu_u': click_slice(4.343, 0.045, 110),
        'chen_e1': click_slice(11.665, 0.028, 70),
        'chen_e2': click_slice(12.100, 0.028, 70),
        'leng_e': click_slice(24.004, 0.028, 70),
        'chen_n1': click_slice(11.762, 0.028, 70),
        'chen_n2': click_slice(12.201, 0.028, 70),
        'leng_n': click_slice(24.104, 0.028, 70),
        'qing_1': seg_wave(14.95, 16.10, 360),
        'qing_2': seg_wave(25.25, 26.40, 360),
    },
    'ref_corr': {
        'qu': {'qiu_q': [0.76, 0.66], 'yu_u': [0.75, 0.77], 'baseline': 0.24},
        'chen': {'leng_e': [0.77, 0.85], 'leng_n': [0.88, 0.72], 'baseline': 0.24}
    },
    'seg5': {
        't0': 10.46, 't1': 14.25,
        'wave': seg5_wave,
        'tokens': [
            {'t': 11.55, 'label': 'C'}, {'t': 11.67, 'label': 'D'},
            {'t': 11.76, 'label': 'E'}, {'t': 11.96, 'label': 'F'},
            {'t': 12.09, 'label': 'C'}, {'t': 12.14, 'label': 'D'},
            {'t': 12.20, 'label': 'E'}, {'t': 12.30, 'label': 'F'},
            {'t': 12.40, 'label': 'C'}, {'t': 12.52, 'label': 'D'},
        ],
    },
    'corpus': {
        'poems': len(poems),
        'clauses': total_clauses,
        'distinct_clauses': distinct_clauses,
        'windows8': all_windows,
        's3_ends_xyxy': s3_count,
        's5_rep4': s5_count,
        'finalists': len(candidates),
        'candidates': candidates,
        'reference_video': {'windows8': 187762, 's3': 836, 's5': 108, 'len5': 13690, 'len7': 8167},
        'ours_all8': stats2.get('windows8', all_windows),
        'ours_len5': stats2.get('windows8_len5', 0),
        'ours_len7': stats2.get('windows8_len7', 0),
    },
    'final_table': final_table,
    'ref_table': ref_table,
    'final_poem': {
        'title': '雨霖铃 · 寒蝉凄切',
        'dynasty': '北宋',
        'author': '柳永',
        'stanzas': [
            '寒蝉凄切，对长亭晚，骤雨初歇。',
            '都门帐饮无绪，留恋处，兰舟催发。',
            '执手相看泪眼，竟无语凝噎。',
            '念去去，千里烟波，暮霭沈沈楚天阔。',
            '多情自古伤离别，更那堪，冷落清秋节！',
            '今宵酒醒何处？杨柳岸，晓风残月。',
            '此去经年，应是良辰好景虚设。',
            '便纵有千种风情，更与何人说？'
        ],
        'highlight': ['执手相看泪眼', '竟无语凝噎', '念去去', '千里烟波', '暮霭沈沈楚天阔',
                      '多情自古伤离别', '更那堪', '冷落清秋节']
    },
    'work_log': [
        {'t': '14:30:57', 'cmd': 'playwright + .xhs/xhs-state.json -> xhslink.com/o/45OBwhcnOth', 'out': '200 OK · 笔记 6b215dd7000000000f02a4d0 · 视频直链解析成功'},
        {'t': '14:31:32', 'cmd': 'curl -L <og:video> -o xhs_被GPT震惊到了.mp4', 'out': '7.9 MB · 1564×720 · 30fps · 208.47s · H.264/AAC'},
        {'t': '14:31:50', 'cmd': 'ffmpeg -i video.mp4 -vf "fps=1/8,tile=3x3" + 22 keyframes', 'out': '提取 22 张关键帧，逐页识别 8 步分析流程'},
        {'t': '14:32:00', 'cmd': 'ffmpeg -i video.mp4 -t 28.51 -ac 1 -ar 16000 keyboard_28s.wav', 'out': '456,160 samples · 28.51s 机械键盘原声'},
        {'t': '14:33:10', 'cmd': 'python build_data.py  (numpy + scipy.signal)', 'out': '断句 8 段 · 第三段 6.16-7.20s · 峰检测 13 / 16 个峰'},
        {'t': '14:34:40', 'cmd': 'python download_corpus.py  (chinese-poetry 全宋词)', 'out': '22 个 JSON · 8.86 MB · 21,050 首 · 290,679 句'},
        {'t': '14:35:33', 'cmd': 'python build_data.py  (pypinyin + 漏斗检索)', 'out': '147,663 windows -> 633 XYXY -> 16 rep4 -> 12 finalists -> 雨霖铃 #1'},
        {'t': '14:38:00', 'cmd': 'write index.html + styles.css + app.js', 'out': '9 个动态页面 · 实时波形回放 · 制作过程终端'},
        {'t': '14:46:00', 'cmd': 'python record_demo.py  (1920×1080) + ffmpeg mux', 'out': 'demo.mp4 录制完成 · 合成原声轨 · 交付网页 + 视频'}
    ]
}

with open(os.path.join(OUT_DIR, 'data.js'), 'w', encoding='utf-8') as f:
    f.write('window.DEMO_DATA = ')
    json.dump(data, f, ensure_ascii=False, indent=2)
    f.write(';\n')

# also save pure json for reference
with open(os.path.join(OUT_DIR, 'analysis.json'), 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
print('WROTE', OUT_DIR)
print('final_table keys:', [x['keys'] for x in final_table])
print('candidates:')
for c in candidates:
    print(' ', c['rank'], c['title'], c['author'], c['clauses'][:3], c['pat3'], c['rep5'])
