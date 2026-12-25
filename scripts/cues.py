"""Turn one edit's local review notes into a separate UTF-8 SRT track."""

import argparse
import csv
import re
import sys
import unicodedata
from pathlib import Path


HEADER = ["版本", "开始", "结束", "意见"]


def milliseconds(value):
    match = re.fullmatch(r"([0-9]{2}):([0-5][0-9]):([0-5][0-9])(?:\.([0-9]{1,3}))?", value)
    if not match:
        raise ValueError("请用 时:分:秒 或 时:分:秒.毫秒，如 00:01:02.350")
    hours, minutes, seconds, fraction = match.groups()
    return (int(hours) * 3600 + int(minutes) * 60 + int(seconds)) * 1000 + int(
        (fraction or "").ljust(3, "0")
    )


def stamp(ms):
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def build(stream, version, duration):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", version):
        raise ValueError("请用简短的版本代号，如 cut2")
    limit = milliseconds(duration)
    if not limit:
        raise ValueError("片长需大于零")
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("请沿用示例表头，每张表只对应一个剪辑版本")

    cues, errors = [], []
    for row in reader:
        if not row:
            continue
        line = reader.line_num
        if len(row) != 4:
            errors.append(f"第 {line} 行列数不符，含英文逗号的意见请用双引号包住")
            continue
        tag, start, end, note = (v.strip() for v in row)
        if tag != version:
            errors.append(f"第 {line} 行版本不符，请在目标版本重新定位")
            continue
        try:
            start, end = milliseconds(start), milliseconds(end)
        except ValueError as exc:
            errors.append(f"第 {line} 行时间格式有误，{exc}")
            continue
        if start >= end:
            errors.append(f"第 {line} 行结束时间需晚于开始时间")
        if end > limit:
            errors.append(f"第 {line} 行超出片长")
        if not note or re.search(r"[<>{}\\]", note) or any(
            unicodedata.category(c) in {"Cc", "Cf", "Zl", "Zp"} for c in note
        ):
            errors.append(f"第 {line} 行请填写单行纯文字，去掉字幕控制符")
        if start < end:
            cues.append((start, end, line, note))

    # Track the furthest end, so a short cue nested inside a long one
    # cannot hide the next overlap. Touching endpoints are allowed.
    far_end, far_line = 0, None
    cues.sort()
    for start, end, line, _ in cues:
        if start < far_end:
            errors.append(f"第 {far_line} 行与第 {line} 行时间重叠")
        if end > far_end:
            far_end, far_line = end, line
    if errors:
        raise ValueError("\n".join(errors))
    if not cues:
        raise ValueError("表内没有审片意见")
    return "\n".join(
        f"{index}\n{stamp(start)} --> {stamp(end)}\n[{version} #{line}] {note}\n"
        for index, (start, end, line, note) in enumerate(cues, 1)
    )


def main():
    parser = argparse.ArgumentParser(description="检查单一版本的审片表，生成独立 SRT 字幕")
    parser.add_argument("table", type=Path, help="UTF-8 CSV")
    parser.add_argument("--version", required=True, help="正在审看的版本代号")
    parser.add_argument("--duration", required=True, help="实际片长，如 00:00:18.500")
    parser.add_argument("--out", type=Path, help="新的 .srt 文件，省略时只在终端预览")
    args = parser.parse_args()
    try:
        with args.table.open(encoding="utf-8-sig", newline="") as stream:
            srt = build(stream, args.version, args.duration)
    except (OSError, csv.Error, UnicodeError):
        parser.error("请检查文件位置、UTF-8 编码和 CSV 引号")
    except ValueError as exc:
        parser.error(str(exc))
    if args.out is None:
        print(srt)
        return
    if args.out.suffix.lower() != ".srt":
        parser.error("输出名须以 .srt 结尾")
    try:
        with args.out.open("x", encoding="utf-8", newline="\r\n") as output:
            output.write(srt)
    except FileExistsError:
        parser.error("目标已存在，请换一个新文件名")
    except OSError:
        parser.error("写入失败，请检查目录和可用空间，勿使用未写完的字幕")
    print("已写入审片字幕。请作为独立字幕轨载入对应版本。")


if __name__ == "__main__":
    sys.exit(main())
