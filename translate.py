# translate_srt_vi.py
import pysrt, argparse, re
from transformers import MarianMTModel, MarianTokenizer

# --- Các cụm không nên dịch (giữ nguyên) ---
NON_SPEECH_RE = re.compile(r"^\s*(\[.*?\]|\(.*?\)|<.*?>|\*.*?\*|♪.*?♪)\s*$")

def load_mt(model_name="Helsinki-NLP/opus-mt-en-vi"):
    tok = MarianTokenizer.from_pretrained(model_name)
    mdl = MarianMTModel.from_pretrained(model_name)
    return tok, mdl

def translate_batch(texts, tokenizer, model, max_len=512):
    # Gộp theo batch để nhanh hơn
    inputs = tokenizer(texts, return_tensors="pt", truncation=True, padding=True, max_length=max_len)
    outputs = model.generate(**inputs, max_length=max_len)
    return [tokenizer.decode(o, skip_special_tokens=True) for o in outputs]

def should_skip(text):
    # Câu không thoại hoặc chỉ nhạc/ghi chú → giữ nguyên
    t = text.strip()
    if not t:
        return True
    if NON_SPEECH_RE.match(t):
        return True
    return False

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="File SRT nguồn (ví dụ: demo3.srt)")
    ap.add_argument("--dst", default=None, help="File SRT đích (mặc định thêm .vi.srt)")
    ap.add_argument("--batch", type=int, default=16, help="Batch size dịch (mặc định 16)")
    ap.add_argument("--glossary", nargs="*", default=[],
                    help="Danh sách thay thế dạng key=value (ép thuật ngữ). VD: PC=PC; dog=chó")
    args = ap.parse_args()

    dst_path = args.dst or (args.src.rsplit(".", 1)[0] + ".vi.srt")
    tokenizer, model = load_mt()

    subs = pysrt.open(args.src, encoding="utf-8")
    to_translate_idx = []
    to_translate_txt = []

    # Gom các câu cần dịch
    for i, sub in enumerate(subs):
        # Hợp nhất multi-line thành một dòng để MT xử lý tốt hơn, vẫn giữ line breaks sau khi nhận kết quả
        original_text = sub.text.replace("\n", " ").strip()
        if should_skip(original_text):
            continue
        to_translate_idx.append(i)
        to_translate_txt.append(original_text)

    # Dịch theo batch
    translated_map = {}
    for b in range(0, len(to_translate_txt), args.batch):
        batch = to_translate_txt[b:b+args.batch]
        vi_batch = translate_batch(batch, tokenizer, model)
        for j, vi in zip(range(b, min(b+args.batch, len(to_translate_txt))), vi_batch):
            translated_map[to_translate_idx[j]] = vi

    # Áp dụng glossary (ép thuật ngữ)
    repl = {}
    for pair in args.glossary:
        if "=" in pair:
            k, v = pair.split("=", 1)
            repl[k.strip()] = v.strip()

    def apply_glossary(text):
        # Thay thế sau dịch (case-sensitive).
        for k, v in repl.items():
            text = text.replace(k, v)
        return text

    # Ghi kết quả vào bản sao SRT
    for i, sub in enumerate(subs):
        if i in translated_map:
            vi_line = apply_glossary(translated_map[i])
            # Khôi phục line-break nhẹ nhàng (tùy bạn muốn 1 hay 2 dòng)
            sub.text = vi_line

    subs.save(dst_path, encoding="utf-8")
    print(f"✅ Đã dịch xong: {dst_path}")

if __name__ == "__main__":
    main()
