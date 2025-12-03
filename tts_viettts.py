from TTS.api import TTS
import pysrt
import os

# --------- Cấu hình ----------
srt_file = "demo5.vi.srt"       # đổi tên nếu file bạn khác
out_dir = "viettts_output"
os.makedirs(out_dir, exist_ok=True)

# Load model VietTTS (nhẹ nhất)
tts = TTS(model_name="tts_models/vi/viettts_female", progress_bar=True, gpu=False)

# Đọc file phụ đề
subs = pysrt.open(srt_file, encoding="utf-8")

print(f"🎙️ Đang tạo {len(subs)} câu thoại tiếng Việt bằng VietTTS...")

for i, sub in enumerate(subs, 1):
    text = sub.text.strip().replace("\n", " ")
    if not text:
        continue
    out_path = os.path.join(out_dir, f"line_{i:04d}.wav")
    print(f"[{i}/{len(subs)}] {text}")
    tts.tts_to_file(text=text, file_path=out_path)

print(f"✅ Hoàn tất! File âm thanh nằm trong thư mục: {out_dir}")
