import argparse
import os
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

MEDIA_EXTS = {
    ".jpg", ".jpeg", ".png", ".webp", ".gif",
    ".mp4", ".3gp", ".mov",
    ".opus", ".m4a", ".mp3", ".aac", ".amr",
}

# Still-image subset of MEDIA_EXTS, used when --images-only is passed.
# Includes .webp because WhatsApp stickers are webp images.
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

# Matches: optional leading [ , date, sep, time (with optional seconds and AM/PM)
# e.g. "[15/03/2024, 14:20:33]" or "3/15/24, 2:20:33 PM"
_LINE_RE = re.compile(
    r"^\[?\s*"
    r"(?P<d1>\d{1,2})[/.-](?P<d2>\d{1,2})[/.-](?P<year>\d{2,4})"
    r"[,\s]+"
    r"(?P<hour>\d{1,2}):(?P<minute>\d{2})(?::(?P<second>\d{2}))?"
    r"\s*(?P<ampm>[APap][Mm])?"
    r"\]?"
)

# WhatsApp attachment markers across locales/OSes:
#   "FILENAME (file attached)"  and  "<attached: FILENAME>"
_ATTACH_RE = re.compile(
    r"(?:<attached:\s*(?P<f1>[^>]+?)\s*>)"
    r"|(?:(?P<f2>[^\s:][^:]*?\.[A-Za-z0-9]+)\s*\((?:file attached|attached)\))"
)

# iOS "Export chat" transcripts prefix lines (and the <attached:> filename)
# with invisible Unicode bidi/directional marks: LRM/RLM and the bidi
# embedding/override/isolate controls. These are formatting-only and never
# part of a real timestamp or filename, so they're safe to strip entirely.
_BIDI_MARKS_RE = re.compile(
    "[‎‏‪-‮⁦-⁩]"
)


def _strip_bidi_marks(text):
    return _BIDI_MARKS_RE.sub("", text)


def _parse_datetime(m, order):
    d1, d2 = int(m["d1"]), int(m["d2"])
    day, month = (d1, d2) if order == "dmy" else (d2, d1)
    year = int(m["year"])
    if year < 100:
        year += 2000
    hour, minute = int(m["hour"]), int(m["minute"])
    second = int(m["second"]) if m["second"] else 0
    ampm = m["ampm"]
    if ampm:
        ampm = ampm.lower()
        if ampm == "pm" and hour != 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
    return datetime(year, month, day, hour, minute, second)


def detect_date_order(text):
    text = _strip_bidi_marks(text)
    saw_first_gt12 = False
    saw_second_gt12 = False
    for line in text.splitlines():
        lm = _LINE_RE.match(line)
        if not lm:
            continue
        d1, d2 = int(lm["d1"]), int(lm["d2"])
        if d1 > 12:
            saw_first_gt12 = True
        if d2 > 12:
            saw_second_gt12 = True
    if saw_first_gt12:
        return "dmy"
    if saw_second_gt12:
        return "mdy"
    return "dmy"


def parse_transcript(text, order="dmy"):
    text = _strip_bidi_marks(text)
    mapping = {}
    for line in text.splitlines():
        lm = _LINE_RE.match(line)
        if not lm:
            continue
        am = _ATTACH_RE.search(line)
        if not am:
            continue
        filename = (am["f1"] or am["f2"]).strip()
        try:
            mapping[filename] = _parse_datetime(lm, order)
        except ValueError:
            continue
    return mapping


def target_name(original, ts, taken):
    ext = os.path.splitext(original)[1].lower()
    if ts is not None:
        stem = ts.strftime("%Y-%m-%d_%H%M%S")
    else:
        base = os.path.basename(original)
        stem, ext = os.path.splitext(base)
    candidate = f"{stem}{ext}"
    i = 2
    while candidate in taken:
        candidate = f"{stem}_{i}{ext}"
        i += 1
    taken.add(candidate)
    return candidate


def extract(zip_path, out_dir, images_only=False, preserve_time=True):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    wanted_exts = IMAGE_EXTS if images_only else MEDIA_EXTS
    taken = set()
    count = 0
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        txt_name = next((n for n in names if n.lower().endswith(".txt")), None)
        if txt_name is not None:
            text = zf.read(txt_name).decode("utf-8", errors="replace")
            order = detect_date_order(text)
            ts_map = parse_transcript(text, order)
        else:
            ts_map = {}
        for name in names:
            ext = os.path.splitext(name)[1].lower()
            if ext not in wanted_exts:
                continue
            basename = os.path.basename(name)
            ts = ts_map.get(basename)
            out_name = target_name(name, ts, taken)
            dest = out_dir / out_name
            with zf.open(name) as src:
                dest.write_bytes(src.read())
            # Set the file's modification/access time to the message timestamp
            # so it sorts and displays by real date. Only possible for files we
            # matched to a transcript timestamp; unmatched files keep "now".
            if preserve_time and ts is not None:
                epoch = ts.timestamp()
                os.utime(dest, (epoch, epoch))
            count += 1
    return count


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Extract media from a WhatsApp 'Export chat' zip, "
        "renamed by message timestamp."
    )
    parser.add_argument("zip_path", help="Path to the WhatsApp export .zip")
    parser.add_argument(
        "-o", "--output", default="media",
        help="Output folder (default: ./media)",
    )
    parser.add_argument(
        "--images-only", action="store_true",
        help="Copy still images only (jpg/png/webp/gif), skipping video and audio",
    )
    parser.add_argument(
        "--no-preserve-time", dest="preserve_time", action="store_false",
        help="Do not set output file dates to the message timestamp "
        "(leave them at extraction time)",
    )
    args = parser.parse_args(argv)
    try:
        count = extract(
            args.zip_path, args.output,
            images_only=args.images_only,
            preserve_time=args.preserve_time,
        )
    except zipfile.BadZipFile:
        print(f"error: {args.zip_path} is not a valid zip file", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"Copied {count} files to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
