#!/usr/bin/env python3
import argparse
import os
import re
import sys
from pathlib import Path

EXIT_CHECK_FAILED = 1
EXIT_INVALID_ARGUMENTS = 2


def host_path(path: str) -> str:
    if os.name == "nt":
        match = re.match(r"^/([A-Za-z])/(.*)$", path)
        if match:
            return f"{match.group(1).upper()}:\\{match.group(2).replace('/', '\\')}"
    return path


def split_lines(text: str) -> list[str]:
    return re.split(r"\r\n|\n|\r", text)


def resolve_input_files(files: list[str], files_from: list[str]) -> list[str]:
    resolved = [file for file in files if file.strip()]
    for source in files_from:
        if source == "-":
            content = sys.stdin.read()
        else:
            source_path = Path(host_path(source))
            if not source_path.is_file():
                raise ValueError(f"File list not found: {source}")
            content = source_path.read_text(encoding="utf-8")
        for line in split_lines(content):
            trimmed = line.strip()
            if trimmed:
                resolved.append(trimmed)
    if not resolved:
        raise ValueError("At least one --file, --files, or --files-from input is required.")
    return resolved


def eol_string(code: str) -> str:
    if code == "LF":
        return "\n"
    if code == "CR":
        return "\r"
    if code == "CRLF":
        return "\r\n"
    raise ValueError("--eol must be one of: LF, CR, CRLF.")


def is_table_line(line: str) -> bool:
    trimmed = line.strip()
    return bool(trimmed) and (trimmed.startswith("|") or trimmed.count("|") >= 2)


def should_skip_line(line: str) -> bool:
    return (
        line == ""
        or line.strip() == ""
        or re.match(r"^\s{0,3}#{1,6}(?:\s|$)", line) is not None
        or is_table_line(line)
    )


def find_break_index(text: str, limit: int) -> int:
    if len(text) <= limit or limit < 1:
        return -1
    protected: set[int] = set()
    position = 0
    while position < len(text):
        start = position
        if text[position] == "\\":
            protected.update(range(position, min(position + 2, len(text))))
            position += 2
            continue
        if text[position] == "`":
            marker = re.match(r"`+", text[position:]).group()
            end = position + len(marker)
            close = re.search(r"(?<!`)" + re.escape(marker) + r"(?!`)", text[end:])
            position = end + close.end() if close else len(text)
        elif text[position] == "[" and (label_end := text.find("](", position)) >= 0:
            position = label_end + 2
            depth = 1
            while position < len(text) and depth:
                char = text[position]
                if char == "\\":
                    position += 2
                    continue
                depth += (char == "(") - (char == ")")
                position += 1
        elif text[position] == "<" and (tag_end := text.find(">", position)) >= 0:
            position = tag_end + 1
        else:
            position += 1
            continue
        protected.update(range(start, position))
    breaks = [index for index, char in enumerate(text) if char.isspace() and index not in protected]
    before = [index for index in breaks if index <= limit]
    return before[-1] if before else next((index for index in breaks if index > limit), -1)


def wrap_with_prefix(content: str, first_prefix: str, next_prefix: str, width: int) -> list[str]:
    lines: list[str] = []
    prefix = first_prefix
    remaining = content
    while True:
        if len(prefix) + len(remaining) <= width:
            lines.append(prefix + remaining)
            return lines
        available = width - len(prefix)
        if available < 1:
            lines.append(prefix + remaining)
            return lines
        break_at = find_break_index(remaining, available)
        if break_at < 0:
            lines.append(prefix + remaining)
            return lines
        head = remaining[:break_at].rstrip()
        tail = remaining[break_at + 1 :].lstrip()
        if head == "":
            lines.append(prefix + remaining)
            return lines
        lines.append(prefix + head)
        remaining = tail
        prefix = next_prefix


def wrap_line(line: str, width: int) -> list[str]:
    if len(line) <= width or should_skip_line(line) or re.match(r"^( {4}|\t)", line):
        return [line]
    quote = re.match(r"^ {0,3}>[ \t]?", line)
    if quote:
        prefix = quote.group()
        return [prefix + part for part in wrap_line(line[len(prefix):], width - len(prefix))]
    hard_break = re.search(r" {2,}$|\\$", line)
    if hard_break:
        parts = wrap_line(line[:hard_break.start()], width)
        parts[-1] += hard_break.group()
        return parts
    match = re.match(r"^(\s*)((?:[-+*])\s+|(?:\d+[.)])\s+)(.*)$", line)
    if match:
        first_prefix = match.group(1) + match.group(2)
        return wrap_with_prefix(match.group(3), first_prefix, " " * len(first_prefix), width)
    prefix_match = re.match(r"^[ \t]*", line)
    prefix = prefix_match.group(0) if prefix_match else ""
    return wrap_with_prefix(line[len(prefix) :], prefix, prefix, width)


def format_markdown(text: str, width: int, newline: str) -> str:
    source_had_final_eol = text.endswith("\n") or text.endswith("\r")
    lines = split_lines(text)
    if source_had_final_eol and lines and lines[-1] == "":
        lines.pop()

    output: list[str] = []
    in_fence = False
    in_front_matter = False
    fence_marker = ""
    raw_html_tag = ""
    for line in lines:
        if not in_fence and not in_front_matter and output == [] and line.lstrip("\ufeff").strip() == "---":
            output.append(line)
            in_front_matter = True
            continue
        if in_front_matter:
            output.append(line)
            if line.strip() in ("---", "..."):
                in_front_matter = False
            continue
        content = re.sub(r"^(?: {0,3}>[ \t]?)+", "", line)
        if raw_html_tag:
            output.append(line)
            if re.search(r"</" + raw_html_tag + r"\s*>", content, re.IGNORECASE):
                raw_html_tag = ""
            continue
        fence_match = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", content)
        if fence_match:
            marker = fence_match.group(1)
            output.append(line)
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif marker[0] == fence_marker[0] and len(marker) >= len(fence_marker) and not fence_match.group(2).strip():
                in_fence = False
                fence_marker = ""
            continue
        if in_fence:
            output.append(line)
            continue
        raw_html = re.match(r"^\s*<(pre|script|style|textarea)(?:\s|>)", content, re.IGNORECASE)
        if raw_html:
            tag = raw_html.group(1).lower()
            if not re.search(r"</" + tag + r"\s*>", content, re.IGNORECASE):
                raw_html_tag = tag
            output.append(line)
            continue
        output.extend(wrap_line(line, width))

    result = newline.join(output)
    if source_had_final_eol:
        result += newline
    return result


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="scripts/md-fmt.py",
        usage="scripts/md-fmt.py --len <positive-int> (--file <path> [--file <path>...] | --files <path> [<path>...] | --files-from <path|->) --eol <LF|CR|CRLF> [--lint-mode <check|fix>]",
    )
    parser.add_argument("--len", dest="width", type=int, required=True)
    parser.add_argument("--file", action="append", default=[])
    parser.add_argument("--files", nargs="+", default=[])
    parser.add_argument("--files-from", action="append", default=[])
    parser.add_argument("--eol", required=True, choices=["LF", "CR", "CRLF"])
    parser.add_argument("--lint-mode", choices=["check", "fix"], default="fix")
    parsed = parser.parse_args(argv)
    if parsed.width < 1:
        raise ValueError("--len must be a positive integer.")
    parsed.file.extend(parsed.files)
    return parsed


def main(argv: list[str]) -> int:
    try:
        parsed = parse_args(argv)
        newline = eol_string(parsed.eol)
        drift: list[str] = []
        for file_path in resolve_input_files(parsed.file, parsed.files_from):
            path = Path(host_path(file_path))
            if not path.is_file():
                raise ValueError(f"File not found: {file_path}")
            text = path.read_text(encoding="utf-8")
            formatted = format_markdown(text, parsed.width, newline)
            if parsed.lint_mode == "check":
                if text != formatted:
                    drift.append(file_path)
                continue
            if text == formatted:
                continue
            path.write_text(formatted, encoding="utf-8", newline="")
        if drift:
            for file_path in drift:
                print(f"markdown file is not formatted: {file_path}")
            return EXIT_CHECK_FAILED
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_INVALID_ARGUMENTS


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
