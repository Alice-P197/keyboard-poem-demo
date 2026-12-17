import asyncio, os, json, subprocess, edge_tts

BASE = r'C:\Users\Fischer\Desktop\键盘听诗演示'
VOICE_DIR = os.path.join(BASE, 'assets', 'voice')
os.makedirs(VOICE_DIR, exist_ok=True)
PROXY = 'http://127.0.0.1:57777'
VOICE = 'zh-CN-YunjianNeural'
RATE = '+18%'
PITCH = '-1Hz'

LINES = [
    ("step_0", "二十八秒五一，只有机械键盘的敲击声，没有任何画面提示。你能听出，它正在敲哪一首诗词吗？现在，开始拆解。"),
    ("step_1", "第一步，断句。每段结尾都有两下几乎相同的重音。凭这八处收尾声，把录音切成八小段。"),
    ("step_2", "第二步，数键数。取第三段六点一六到七点二零秒。两组阈值，检测出十三和十六个峰；合并按下与回弹，粗估七到八键。"),
    ("step_3", "第三步，重复声型。第三段末尾四下，间隔只差三毫秒，波形几乎一致：A、B、A、B。换成全拼，就是 Q、U、Q、U，念去去。"),
    ("step_4", "第四步，看第五段。暮霭沉沉楚天阔：CHEN，CHEN，CHU。前两下，又响了第三次。"),
    ("step_5", "第五步，全宋词漏斗。两万一千零五十首宋词，十四万七千六百六十三个连续八句窗口。筛出第三句末尾 A B A B，第五句叠音，再跨句同音，只剩十二组。第一名，柳永，雨霖铃。"),
    ("step_6", "第六步，交叉核对。用秋、语、冷三个参照字，比对两次去、两次沉；再验证多情与清秋，同为 QING。相关系数远高于基线。"),
    ("step_7", "第七步，把八句全拼键数，和录音估计对照。五句落在区间内，另外三句只差一到两键。"),
    ("step_8", "最终答案：北宋柳永，雨霖铃。从二十八点五秒的键盘噪声，到九百年前的词句。这不是猜，这是信号处理、语言约束与工程检索的闭环。"),
    ("outro", "整个网页、数据分析与演示视频，全部由 AI Agent 端到端完成。听键成诗。"),
]

async def synth(name, text):
    mp3 = os.path.join(VOICE_DIR, name + '.mp3')
    if os.path.exists(mp3) and os.path.getsize(mp3) > 2000:
        return mp3
    for attempt in range(3):
        try:
            comm = edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH, proxy=PROXY)
            await comm.save(mp3)
            if os.path.getsize(mp3) > 1000:
                return mp3
        except Exception as e:
            print('retry', name, repr(e))
            await asyncio.sleep(1.2)
    raise RuntimeError('failed ' + name)

async def main():
    for name, text in LINES:
        p = await synth(name, text)
        dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p], capture_output=True, text=True).stdout.strip())
        print(f'{name}: {dur:.2f}s  {os.path.getsize(p)} bytes')

asyncio.run(main())
