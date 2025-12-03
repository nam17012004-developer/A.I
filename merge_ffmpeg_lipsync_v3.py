import os, json, subprocess, pysrt

# ---- ĐƯỜNG DẪN FFMPEG/FFPROBE (máy của bạn) ----
FFMPEG  = r"C:\ffmpeg\ffmpeg-8.0-full_build\bin\ffmpeg.exe"
FFPROBE = r"C:\ffmpeg\ffmpeg-8.0-essentials_build\ffmpeg-8.0-essentials_build\bin\ffprobe.exe"

# ---- CẤU HÌNH FILE ----
VIDEO  = "demo5.mp4"       # video gốc
SRT    = "demo5.vi.srt"    # phụ đề VI bạn đã dùng để TTS
INDIR  = "piper_out"       # nơi chứa line_0001.wav, line_0002.wav, ...
OUTA   = "final_audio_sync.m4a"
GLOBAL_OFFSET_MS = 0       # nếu thấy lệch đều, chỉnh +/- 40..120 ms

# ---- GIOI HẠN TỐC ĐỘ ATEMPO ----
ATEMPO_MIN = 0.80
ATEMPO_MAX = 1.35

def to_ms(t):
    return (t.hours*3600 + t.minutes*60 + t.seconds)*1000 + t.milliseconds

def probe_duration_sec(path):
    """Trả về duration (giây) của file audio/video."""
    p = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
                       capture_output=True, text=True, check=True)
    return float(json.loads(p.stdout)["format"]["duration"])

def atempo_chain(f):
    # ffmpeg atempo chỉ cho 0.5..2.0 mỗi bước -> chia nhỏ nếu vượt biên
    chain = []
    f = max(ATEMPO_MIN, min(ATEMPO_MAX, f))
    rem = f
    while rem < 0.5 or rem > 2.0:
        if rem < 0.5:
            chain.append("atempo=0.5"); rem /= 0.5
        else:
            chain.append("atempo=2.0"); rem /= 2.0
    chain.append(f"atempo={rem:.5f}")
    return ",".join(chain)

# 1) Lấy độ dài video để cắt trần
vid_dur = probe_duration_sec(VIDEO)
print(f"[INFO] Video duration = {vid_dur:.3f}s")

# 2) Đọc phụ đề
subs = pysrt.open(SRT, encoding="utf-8")
if not subs:
    raise SystemExit(f"SRT rỗng hoặc không đọc được: {SRT}")

first_ms = to_ms(subs[0].start)
print(f"[INFO] SRT lines = {len(subs)}, first_start = {first_ms} ms")

# 3) Chuẩn bị inputs và filter cho FFmpeg
inputs = []
filters = []
idx = 0
debug_preview = 0

for i, sub in enumerate(subs, 1):
    wav = os.path.join(INDIR, f"line_{i:04d}.wav")
    if not os.path.exists(wav):
        continue

    slot_ms = to_ms(sub.end) - to_ms(sub.start)
    if slot_ms <= 0:
        continue
    slot_s = slot_ms / 1000.0

    # đo duration WAV hiện tại
    try:
        src_s = max(0.02, probe_duration_sec(wav))
    except Exception:
        # fallback an toàn
        src_s = max(0.02, slot_s)

    # hệ số tốc độ
    factor = slot_s / src_s
    f_clamped = max(ATEMPO_MIN, min(ATEMPO_MAX, factor))
    chain = atempo_chain(f_clamped)

    # độ dài ước tính sau kẹp tốc độ
    est_s  = src_s * f_clamped
    est_ms = int(est_s * 1000)

    # căn giữa trong slot
    slot_start_ms = max(0, (to_ms(sub.start) - first_ms) + GLOBAL_OFFSET_MS)
    lead_ms = max(0, (slot_ms - est_ms) // 2)  # chèn lặng trước cho tự nhiên
    start_with_lead = slot_start_ms + lead_ms

    # ghép filters: (cắt lặng + cân âm) -> định dạng -> kéo/thu -> pad -> đặt delay
    # lưu ý: dùng "ms|ms" để tương thích mono/stereo
    per_input = (
        f"[{idx}:a]"
        f"silenceremove=start_periods=1:start_silence=0.12:start_threshold=-40dB:"
        f"stop_periods=1:stop_silence=0.18:stop_threshold=-40dB,"
        f"dynaudnorm=f=200:g=15,"
        f"aformat=sample_fmts=s16:sample_rates=22050:channel_layouts=mono,"
        f"{chain},"
        f"apad=pad_dur=1,"
        f"adelay={start_with_lead}|{start_with_lead}[a{idx}]"
    )

    inputs += ["-i", wav]
    filters.append(per_input)

    if debug_preview < 5:
        print(f"[DBG] line={i} slot={slot_ms}ms src≈{src_s:.2f}s factor={factor:.2f} -> clamp={f_clamped:.2f} start={start_with_lead}ms")
        debug_preview += 1

    idx += 1

if idx == 0:
    raise SystemExit("Không thấy WAV nào để trộn (piper_out trống?).")

# mix + cắt trần = độ dài video
mix_ins = "".join(f"[a{k}]" for k in range(idx))
fc = (
    ";".join(filters) + ";" +
    f"{mix_ins}amix=inputs={idx}:normalize=0,"
    f"atrim=0:{vid_dur+0.2},asetpts=N/SR/TB[outa]"
)

cmd = [FFMPEG, "-y"] + inputs + [
    "-filter_complex", fc,
    "-map", "[outa]",
    "-c:a", "aac", "-b:a", "96k",
    OUTA
]

print(f"[FFMPEG] lipsync v3: segments={idx}, cap={vid_dur:.2f}s")
subprocess.run(cmd, check=True)
print("[OK] Saved:", OUTA)
