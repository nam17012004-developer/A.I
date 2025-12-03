import os
import pysrt
import subprocess
import argparse

# Mặc định cũ của bạn
DEFAULT_SRT = "demo.vi.srt"
MODEL = r"model\vi\vi_VN-vais1000-medium.onnx"
CFG   = r"model\vi\vi_VN-vais1000-medium.onnx.json"
DEFAULT_OUTDIR = "piper_out"

parser = argparse.ArgumentParser()
parser.add_argument("--srt", default=DEFAULT_SRT, help="Đường dẫn file SRT đầu vào (VI).")
parser.add_argument("--outdir", default=DEFAULT_OUTDIR, help="Thư mục output WAV.")
args = parser.parse_args()

SRT = args.srt
OUTDIR = args.outdir

os.makedirs(OUTDIR, exist_ok=True)
subs = pysrt.open(SRT, encoding="utf-8")

for i, sub in enumerate(subs, 1):
    text = sub.text.replace("\n", " ").strip()
    if not text:
        continue
    outwav = os.path.join(OUTDIR, f"line_{i:04d}.wav")

    cmd = [
        "piper",
        "-m", MODEL,
        "-c", CFG,
        "-f", outwav,
        "-t", text
    ]
    print(f"[{i}/{len(subs)}] {text}")
    subprocess.run(cmd, check=True)

print("✅ Xong! File WAV nằm trong:", OUTDIR)
