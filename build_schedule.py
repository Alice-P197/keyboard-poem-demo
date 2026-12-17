import os, json, math, subprocess

BASE = r'C:\Users\Fischer\Desktop\键盘听诗演示'
VOICE_DIR = os.path.join(BASE, 'assets', 'voice')
SCHED_JSON = os.path.join(BASE, 'demo_schedule.json')
SCHED_JS = os.path.join(BASE, 'schedule.js')

def dur_of(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p], capture_output=True, text=True)
    return float(r.stdout.strip())

VOICE_NAMES = ['step_0', 'step_1', 'step_2', 'step_3', 'step_4', 'step_5', 'step_6', 'step_7', 'step_8']
vdurs = {n: dur_of(os.path.join(VOICE_DIR, n + '.mp3')) for n in VOICE_NAMES + ['outro']}
print('voice durations:', {k: round(v, 2) for k, v in vdurs.items()})

# keyboard slice visual/audio events per step (offsets in ms within step)
KB = {
    0: {'at': 400, 'from': 0.0, 'rate': 1.0, 'dur': 6200},
    1: {'at': 300, 'from': 5.94, 'rate': 1.0, 'dur': 1600},
    2: {'at': 300, 'from': 6.28, 'rate': 0.55, 'dur': 2500},
    3: {'at': 300, 'from': 11.05, 'rate': 0.55, 'dur': 3000},
    7: {'at': 400, 'from': 14.25, 'rate': 1.0, 'dur': 8500},
}

steps = []
cursor = 0.0
for i in range(8):
    vd = vdurs[f'step_{i}']
    lead = 0.45 if i != 0 else 0.60
    tail = 1.35 if i not in (5, 7) else 2.0
    dur = round(lead + vd + tail, 1)
    # ensure keyboard slice fits within step
    if i in KB:
        k_end = KB[i]['at'] / 1000 + KB[i]['dur'] / 1000
        dur = max(dur, round(k_end + 1.2, 1))
    entry = {
        'step': i,
        'dur': int(round(dur * 1000)),
        'voice': {'name': f'step_{i}', 'at': int(round(lead * 1000)), 'dur': int(round(vd * 1000))},
    }
    if i in KB:
        entry['audio'] = KB[i]
    steps.append(entry)
    print(f'step {i}: dur={dur:.1f}s (voice {vd:.2f}s at +{lead:.2f}s)')
    cursor += dur

outro_lead = 0.7
outroDur = round(outro_lead + vdurs['outro'] + 1.9, 1)
total = round(cursor + outroDur, 2)
print(f'outro: {outroDur:.1f}s (voice {vdurs["outro"]:.2f}s) | total video {total:.1f}s')

schedule = {
    'steps': [
        {'step': s['step'], 'dur': s['dur'], **({'audio': s['audio']} if 'audio' in s else {})}
        for s in steps
    ],
    'outroDur': int(round(outroDur * 1000)),
    'meta': {
        'voiceLead': outro_lead,
        'outroVoice': 'outro',
        'stepMeta': steps,
        'total': total,
    }
}
with open(SCHED_JSON, 'w', encoding='utf-8') as f:
    json.dump(schedule, f, ensure_ascii=False, indent=2)
with open(SCHED_JS, 'w', encoding='utf-8') as f:
    f.write('window.DEMO_SCHEDULE = ' + json.dumps({'steps': schedule['steps'], 'outroDur': schedule['outroDur']}, ensure_ascii=False) + ';\n')
print('WROTE', SCHED_JSON, SCHED_JS)
