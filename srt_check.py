#!/usr/bin/env python3
"""Check the timing and readability of an SRT subtitle file."""

import argparse
import html
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
import re
import sys
import unicodedata
from typing import Iterator, Optional


CLOCK = r"[0-9]{2,6}:[0-5][0-9]:[0-5][0-9],[0-9]{3}"
TIMING_LINE = re.compile(
    rf"({CLOCK})\s*-->\s*({CLOCK})"
    r"(?:\s+X1:[0-9]+\s+X2:[0-9]+\s+Y1:[0-9]+\s+Y2:[0-9]+)?"
)
FORMATTING = re.compile(r"</?(?:b|i|u|s|font)(?:[ \t]+[^<>]*)?>", re.IGNORECASE)


@dataclass(frozen=True)
class Finding:
    code: str
    line: int
    cue: Optional[str]
    message: str


@dataclass(frozen=True)
class Cue:
    number: str
    line: int
    start: int
    end: int
    text: list[str]


def blocks(content: str, findings: list[Finding]) -> Iterator[tuple[int, list[str]]]:
    lines = content.split("\n")
    block: list[str] = []
    start = 0
    for offset, line in enumerate(lines):
        if not line.strip():
            if block:
                yield start, block
                block = []
            continue

        if (
            len(block) >= 2
            and re.fullmatch(r"[0-9]+", line.strip())
            and offset + 1 < len(lines)
            and TIMING_LINE.fullmatch(lines[offset + 1].strip())
        ):
            findings.append(Finding("missing_separator", offset + 1, line.strip(), "这条字幕前缺少空行。"))
            yield start, block
            block = []
        if not block:
            start = offset + 1
        block.append(line)
    if block:
        yield start, block


def milliseconds(clock: str) -> int:
    hours, minutes, seconds, fraction = map(int, re.split("[:,]", clock))
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + fraction


def visible_length(line: str) -> int:
    visible = html.unescape(FORMATTING.sub("", line))
    normalized = unicodedata.normalize("NFC", visible)
    return sum(not character.isspace() for character in normalized)


def read_cues(content: str, findings: list[Finding]) -> list[Cue]:
    cues = []
    saw_block = False
    for line, block in blocks(content, findings):
        saw_block = True
        number = block[0].strip()
        if not re.fullmatch(r"[0-9]+", number):
            findings.append(Finding("invalid_index", line, None, "字幕块应以数字序号开头。"))
            continue
        if len(block) < 2:
            findings.append(Finding("missing_timing", line, number, "缺少时间轴。"))
            continue
        timing = TIMING_LINE.fullmatch(block[1].strip())
        if not timing:
            findings.append(Finding("invalid_timing", line + 1, number, "时间轴应采用 HH:MM:SS,mmm --> HH:MM:SS,mmm。"))
            continue
        start, end = (milliseconds(value) for value in timing.groups())
        if start >= end:
            findings.append(Finding("invalid_interval", line + 1, number, "结束时间应晚于开始时间。"))
            continue
        cues.append(Cue(number, line, start, end, block[2:]))
    if not saw_block:
        findings.append(Finding("empty_file", 1, None, "没有找到字幕块。"))
    return cues


def inspect(content: str, max_line_chars: int, max_cps: float, min_duration_ms: int) -> list[Finding]:
    findings: list[Finding] = []
    cues = read_cues(content, findings)
    previous: Optional[Cue] = None
    for cue in cues:
        if previous is not None and cue.start < previous.start:
            findings.append(Finding("out_of_order", cue.line + 1, cue.number, "开始时间早于上一条字幕。"))
        previous = cue

        duration = cue.end - cue.start
        if duration < min_duration_ms:
            findings.append(Finding("short_duration", cue.line + 1, cue.number, f"仅显示 {duration} 毫秒，低于 {min_duration_ms} 毫秒。"))

        lengths = [visible_length(line) for line in cue.text]
        total = sum(lengths)
        if not total:
            findings.append(Finding("empty_text", cue.line + 2 if cue.text else cue.line + 1, cue.number, "缺少可显示的字幕文字。"))
            continue
        for offset, length in enumerate(lengths, start=2):
            if length > max_line_chars:
                findings.append(Finding("long_line", cue.line + offset, cue.number, f"单行 {length} 字，超过 {max_line_chars} 字。"))
        speed = total * 1000 / duration
        if speed > max_cps:
            findings.append(Finding("fast_reading", cue.line + 1, cue.number, f"阅读速度约 {speed:.2f} 字/秒，超过 {max_cps:g} 字/秒。"))

    latest_end: Optional[Cue] = None
    for cue in sorted(cues, key=lambda item: (item.start, item.line)):
        if latest_end is not None and cue.start < latest_end.end:
            overlap = min(cue.end, latest_end.end) - cue.start
            findings.append(Finding("overlap", cue.line + 1, cue.number, f"与第 {latest_end.line} 行的字幕 {latest_end.number} 重叠 {overlap} 毫秒。"))
        if latest_end is None or cue.end > latest_end.end:
            latest_end = cue
    return sorted(findings, key=lambda finding: finding.line)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="检查 SRT 字幕的格式、时间轴和阅读速度。")
    parser.add_argument("file", type=Path, metavar="SRT")
    parser.add_argument("--max-line-chars", type=int, default=20, help="单行字数上限，默认 20。")
    parser.add_argument("--max-cps", type=float, default=12.0, help="每秒字数上限，默认 12。")
    parser.add_argument("--min-duration-ms", type=int, default=700, help="最短显示时间，单位毫秒，默认 700。")
    parser.add_argument("--format", choices=("text", "json"), default="text", help="报告格式，默认 text。")
    args = parser.parse_args(argv)
    if args.max_line_chars <= 0 or args.min_duration_ms <= 0:
        parser.error("--max-line-chars 和 --min-duration-ms 必须是正整数。")
    if not math.isfinite(args.max_cps) or args.max_cps <= 0:
        parser.error("--max-cps 必须是有限正数。")

    try:
        content = args.file.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        print(f"无法读取 {args.file}，请以 UTF-8 编码导出字幕。", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"无法读取 {args.file}：{error.strerror or error}", file=sys.stderr)
        return 2

    findings = inspect(content, args.max_line_chars, args.max_cps, args.min_duration_ms)
    if args.format == "json":
        print(json.dumps({"file": str(args.file), "issues": [asdict(finding) for finding in findings]}, ensure_ascii=False, indent=2))
    elif findings:
        print(f"{args.file} · 发现 {len(findings)} 处问题")
        for finding in findings:
            label = f"第 {finding.line} 行"
            if finding.cue is not None:
                label += f" · 字幕 {finding.cue}"
            print(f"{label}  {finding.message}")
    else:
        print(f"{args.file} · 未发现问题")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
