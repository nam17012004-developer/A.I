import os
import uuid
import subprocess
from flask import Flask, request, send_file, send_from_directory

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
WORK_DIR = os.path.join(BASE_DIR, "work")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(WORK_DIR, exist_ok=True)

PYTHON = "py"
PY_VER = "-3.11"


def run_cmd(cmd_list, cwd=None):
    if cwd is None:
        cwd = BASE_DIR
    print(">> CMD:", " ".join(cmd_list), "| CWD:", cwd)
    subprocess.run(cmd_list, check=True, cwd=cwd)


def get_video_duration_sec(path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=nw=1:nk=1",
            path
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=BASE_DIR
    )
    return float(result.stdout.strip())


@app.route("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/api/dub", methods=["POST"])
def api_dub():
    if "video" not in request.files:
        return "Thiếu file 'video' trong form-data", 400

    f = request.files["video"]
    if f.filename == "":
        return "File trống", 400

    job_id = str(uuid.uuid4())[:8]
    ext = os.path.splitext(f.filename)[1] or ".mp4"
    in_filename = f"{job_id}_input{ext}"
    in_path = os.path.join(UPLOAD_DIR, in_filename)
    f.save(in_path)

    base_prefix = os.path.join(WORK_DIR, job_id)
    srt_en = base_prefix + ".srt"
    srt_vi = base_prefix + ".vi.srt"
    piper_dir = os.path.join(WORK_DIR, f"piper_{job_id}")
    os.makedirs(piper_dir, exist_ok=True)
    final_audio = base_prefix + "_final_audio_sync.m4a"
    dubbed_no_sub = base_prefix + "_dubbed.mp4"
    dubbed_with_sub = base_prefix + "_dubbed_hardsub.mp4"

    try:
        # 1) TRANSCRIBE
        run_cmd([
            PYTHON, PY_VER, "transcribe.py",
            in_path,
            "--model", "small",        # nhẹ hơn medium cho web
            "--language", "en",
            "--device", "cpu",
            "--compute-type", "int8",
            "--vad",
            "--out-prefix", base_prefix
        ])

        # 2) TRANSLATE
        run_cmd([
            PYTHON, PY_VER, "translate.py",
            "--src", srt_en,
            "--batch", "16"
        ])

        # 3) PIPER TTS (dùng SRT VI riêng & thư mục WAV riêng)
        run_cmd([
            PYTHON, PY_VER, "piper_from_srt.py",
            "--srt", srt_vi,
            "--outdir", piper_dir
        ])

        # 4) MERGE + LIPSYNC (dùng video gốc + WAV riêng)
        run_cmd([
            PYTHON, PY_VER, "merge_ffmpeg_lipsync_warp.py",
            "--video", in_path,
            "--srt", srt_vi,
            "--indir", piper_dir,
            "--outa", final_audio
        ])

        # 5) GHÉP AUDIO VÀO VIDEO
        dur = get_video_duration_sec(in_path)
        dur_str = f"{dur:.3f}"

        run_cmd([
            "ffmpeg", "-y",
            "-i", in_path,
            "-i", final_audio,
            "-filter_complex", f"[1:a]apad=pad_dur=60,atrim=0:{dur_str}[aud]",
            "-map", "0:v",
            "-map", "[aud]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            dubbed_no_sub
        ])

        # 6) HARD SUB
        # Dùng đường dẫn tương đối cho SRT để tránh lỗi ffmpeg với "C:/...:..."
        srt_vi_rel = os.path.relpath(srt_vi, BASE_DIR).replace("\\", "/")
        filter_expr = (
            "subtitles=" + srt_vi_rel +
            ":charenc=UTF-8:"
            "force_style='FontName=Arial,FontSize=18,Outline=1.5,Shadow=0,MarginV=35,Alignment=2'"
        )

        run_cmd([
            "ffmpeg", "-y",
            "-i", dubbed_no_sub,
            "-vf", filter_expr,
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "23",
            "-c:a", "copy",
            dubbed_with_sub
        ])

        return send_file(dubbed_with_sub, mimetype="video/mp4")

    except subprocess.CalledProcessError as e:
        return f"Lỗi khi chạy lệnh: {e}", 500
    except Exception as e:
        return f"Lỗi: {e}", 500


if __name__ == "__main__":
    app.run(debug=True)
