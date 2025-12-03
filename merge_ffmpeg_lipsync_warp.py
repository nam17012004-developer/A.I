import os, json, pysrt, subprocess, argparse

# ==== ĐƯỜNG DẪN FFMPEG / FFPROBE ====
FFMPEG  = r"C:\ffmpeg\ffmpeg-8.0-full_build\bin\ffmpeg.exe"
FFPROBE = r"C:\ffmpeg\ffmpeg-8.0-essentials_build\ffmpeg-8.0-essentials_build\bin\ffprobe.exe"

# ==== DEFAULT FILES (giữ để chạy kiểu cũ) ====
DEFAULT_VIDEO = "demo5.mp4"
DEFAULT_SRT   = "demo.vi.srt"
DEFAULT_INDIR = "piper_out"
DEFAULT_OUTA  = "final_audio_sync.m4a"

# ==== THAM SỐ CĂN CHỈNH MẶC ĐỊNH ====
DEFAULT_START_OFFSET_MS = 0
DEFAULT_END_OFFSET_MS   = -200
ATEMPO_MIN = 0.85
ATEMPO_MAX = 1.25

parser = argparse.ArgumentParser()
parser.add_argument("--video", default=DEFAULT_VIDEO, help="Video gốc.")
parser.add_argument("--srt", default=DEFAULT_SRT, help="Phụ đề tiếng Việt.")
parser.add_argument("--indir", default=DEFAULT_INDIR, help="Thư mục chứa các line_0001.wav, ...")
parser.add_argument("--outa", default=DEFAULT_OUTA, help="File audio output (m4a).")
parser.add_argument("--start_offset_ms", type=int, default=DEFAULT_START_OFFSET_MS,
                    help="Offset ở đầu (ms).")
parser.add_argument("--end_offset_ms", type=int, default=DEFAULT_END_OFFSET_MS,
                    help="Offset ở cuối (ms).")
args = parser.parse_args()

VIDEO = args.video
SRT   = args.srt
INDIR = args.indir
OUTA  = args.outa
START_OFFSET_MS = args.start_offset_ms
END_OFFSET_MS   = args.end_offset_ms

def to_ms(t): 
    return (t.hours*3600 + t.minutes*60 + t.seconds)*1000 + t.milliseconds

def probe_sec(path):
    p = subprocess.run([FFPROBE,"-v","error","-show_entries","format=duration","-of","json",path],
                       capture_output=True, text=True, check=True)
    return float(json.loads(p.stdout)["format"]["duration"])

def atempo_chain(f):
    parts = []
    rem = max(ATEMPO_MIN, min(ATEMPO_MAX, f))
    while rem < 0.5 or rem > 2.0:
        if rem < 0.5: parts.append("atempo=0.5"); rem /= 0.5
        else:         parts.append("atempo=2.0");  rem /= 2.0
    parts.append(f"atempo={rem:.5f}")
    return ",".join(parts)

# 1) Lấy độ dài video
vid_dur = probe_sec(VIDEO)

# 2) Đọc phụ đề
subs = pysrt.open(SRT, encoding="utf-8")
assert subs, "Không tìm thấy hoặc SRT rỗng!"
first_ms = to_ms(subs[0].start)
last_ms  = to_ms(subs[-1].end)
span_ms  = max(1, last_ms - first_ms)

inputs, filters, idx = [], [], 0

for i, sub in enumerate(subs, 1):
    wav = os.path.join(INDIR, f"line_{i:04d}.wav")
    if not os.path.exists(wav):
        print(f"[WARN] Bỏ qua {wav} (không có file)")
        continue

    slot_start = to_ms(sub.start)
    slot_end   = to_ms(sub.end)
    slot_ms    = slot_end - slot_start
    if slot_ms <= 0:
        continue
    slot_s = slot_ms / 1000.0

    try:
        src_s = max(0.02, probe_sec(wav))
    except:
        continue

    factor = slot_s / src_s
    f_clamped = max(ATEMPO_MIN, min(ATEMPO_MAX, factor))
    chain = atempo_chain(f_clamped)

    rel = (slot_start - first_ms) / span_ms
    offset_ms = int(START_OFFSET_MS + rel * (END_OFFSET_MS - START_OFFSET_MS))

    est_ms = int(src_s * f_clamped * 1000)
    lead = max(0, (slot_ms - est_ms)//2)

    start_ms = max(0, (slot_start - first_ms) + offset_ms + lead)

    inputs += ["-i", wav]
    filters.append(
        f"[{idx}:a]aformat=sample_fmts=s16:sample_rates=22050:channel_layouts=mono,"
        f"{chain},adelay={start_ms}|{start_ms}[a{idx}]"
    )
    idx += 1

assert idx > 0, "Không có file WAV nào để trộn!"

mix_ins = "".join(f"[a{k}]" for k in range(idx))
fc = (
    ";".join(filters) + ";" +
    f"{mix_ins}amix=inputs={idx}:normalize=0,"
    f"atrim=0:{vid_dur+0.2},asetpts=N/SR/TB[out]"
)

cmd = [FFMPEG,"-y"] + inputs + [
    "-filter_complex", fc,
    "-map","[out]",
    "-c:a","aac","-b:a","96k",
    OUTA
]

print(f"[FFMPEG] warp mix: {idx} segments, offset đầu={START_OFFSET_MS}ms, cuối={END_OFFSET_MS}ms")
subprocess.run(cmd, check=True)
print("[✅] Xong rồi:", OUTA)
