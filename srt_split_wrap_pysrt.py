# srt_split_wrap_pysrt.py
import sys, re, textwrap, math
import pysrt

WIDTH = 36        # ~36 ký tự/line
MAX_LINES = 2     # tối đa 2 dòng/cue
MIN_DUR_S = 1.0   # tối thiểu 1.0 giây/cue sau khi tách

def wrap_keep_all(txt, width):
    one = re.sub(r"\s+", " ", txt).strip()
    return textwrap.wrap(one, width=width, break_long_words=False, break_on_hyphens=False)

def split_cue(sub, width=36, max_lines=2, min_dur_s=1.0):
    start_ms = sub.start.ordinal     # pysrt: ms từ 00:00:00,000
    end_ms   = sub.end.ordinal
    total_ms = max(1, end_ms - start_ms)

    lines = wrap_keep_all(sub.text, width)
    if not lines:
        return [(start_ms, end_ms, "")]

    # gom thành các khối (mỗi khối <=2 dòng)
    chunks = []
    for i in range(0, len(lines), max_lines):
        chunks.append("\n".join(lines[i:i+max_lines]))

    # phân bổ thời lượng theo số ký tự (không tính khoảng trắng)
    char_lens = [max(1, len(re.sub(r"\s+", "", c))) for c in chunks]
    total_chars = sum(char_lens)
    alloc = [max(int(total_ms * L / total_chars), int(min_dur_s*1000)) for L in char_lens]

    # nếu tổng > total_ms do min_dur_s, co bớt 1ms/lần cho đều
    extra = sum(alloc) - total_ms
    k = 0
    while extra > 0 and any(a > int(min_dur_s*1000) for a in alloc):
        i = k % len(alloc)
        if alloc[i] > int(min_dur_s*1000):
            alloc[i] -= 1
            extra -= 1
        k += 1

    # tạo danh sách cue (ms)
    out = []
    cur = start_ms
    for i, a in enumerate(alloc):
        s = cur
        e = min(end_ms, s + a)
        if i == len(alloc) - 1:
            e = end_ms  # ép cue cuối khớp end gốc
        out.append((s, e, chunks[i]))
        cur = e
    return out

def ms_to_subrip_time(ms):
    # trả về pysrt.SubRipTime
    s, ms = divmod(int(ms), 1000)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return pysrt.SubRipTime(h, m, s, ms)


def main(inp, outp, width=36):
    subs = pysrt.open(inp, encoding='utf-8')
    new_list = pysrt.SubRipFile()

    for sub in subs:
        pieces = split_cue(sub, width=width, max_lines=MAX_LINES, min_dur_s=MIN_DUR_S)
        for (s_ms, e_ms, txt) in pieces:
            new_list.append(pysrt.SubRipItem(
                index=len(new_list)+1,
                start=ms_to_subrip_time(s_ms),
                end=ms_to_subrip_time(e_ms),
                text=txt
            ))

    new_list.clean_indexes()
    new_list.save(outp, encoding='utf-8')
    print(f"[OK] wrote: {outp} ({len(new_list)} cues)")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: py -3.11 srt_split_wrap_pysrt.py input.srt output.srt [width]")
        sys.exit(1)
    width = int(sys.argv[3]) if len(sys.argv) >= 4 else WIDTH
    main(sys.argv[1], sys.argv[2], width)
