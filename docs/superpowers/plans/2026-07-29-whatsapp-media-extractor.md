# WhatsApp Export Media Extractor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A single-file Python script that reads a WhatsApp "Export chat" `.zip` and copies all media into an output folder renamed by message timestamp.

**Architecture:** One module `wa_extract.py` with small pure functions (`parse_transcript`, `detect_date_order`, `target_name`) and one I/O orchestrator (`extract`), driven by an argparse `main`. Pure functions are tested in isolation with synthetic in-memory zips; no real WhatsApp data.

**Tech Stack:** Python 3 standard library only (`zipfile`, `datetime`, `re`, `argparse`, `pathlib`, `io`). Tests use `pytest`.

## Global Constraints

- Python 3 standard library only — no third-party runtime dependencies. `pytest` is a dev/test dependency only.
- Single runtime file: `wa_extract.py` at repo root.
- Never extract the zip to disk; read entries in-memory via `zipfile`.
- Media extensions (lowercased): `.jpg .jpeg .png .webp .gif .mp4 .3gp .mov .opus .m4a .mp3 .aac .amr`.
- Timestamp output format: `YYYY-MM-DD_HHMMSS`.
- Collision suffixes: `_2`, `_3`, … inserted before the extension.
- Date order default when undetermined: day-first (`dmy`).

---

### Task 1: Transcript parsing → filename→timestamp map

**Files:**
- Create: `wa_extract.py`
- Test: `tests/test_wa_extract.py`

**Interfaces:**
- Produces: `parse_transcript(text: str, order: str = "dmy") -> dict[str, datetime]` — maps each attached filename to its message `datetime`. `order` is `"dmy"` or `"mdy"`. Lines without a `(file attached)` / `<attached:>` marker are ignored.
- Produces module-level constant `MEDIA_EXTS: set[str]` (the lowercased extensions from Global Constraints).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_wa_extract.py
from datetime import datetime
import wa_extract


def test_parse_transcript_bracketed_dmy():
    text = (
        "[15/03/2024, 14:20:33] Alice: IMG-20240315-WA0001.jpg (file attached)\n"
        "[15/03/2024, 14:21:00] Bob: hello there\n"
        "[16/03/2024, 09:05:10] Alice: VID-20240316-WA0002.mp4 (file attached)\n"
    )
    result = wa_extract.parse_transcript(text, order="dmy")
    assert result == {
        "IMG-20240315-WA0001.jpg": datetime(2024, 3, 15, 14, 20, 33),
        "VID-20240316-WA0002.mp4": datetime(2024, 3, 16, 9, 5, 10),
    }


def test_parse_transcript_mdy_and_12h():
    text = "[3/15/24, 2:20:33 PM] Alice: IMG-1.jpg (file attached)\n"
    result = wa_extract.parse_transcript(text, order="mdy")
    assert result == {"IMG-1.jpg": datetime(2024, 3, 15, 14, 20, 33)}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_wa_extract.py -v`
Expected: FAIL — `AttributeError: module 'wa_extract' has no attribute 'parse_transcript'`

- [ ] **Step 3: Write minimal implementation**

```python
# wa_extract.py
import re
from datetime import datetime

MEDIA_EXTS = {
    ".jpg", ".jpeg", ".png", ".webp", ".gif",
    ".mp4", ".3gp", ".mov",
    ".opus", ".m4a", ".mp3", ".aac", ".amr",
}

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


def parse_transcript(text, order="dmy"):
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_wa_extract.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add wa_extract.py tests/test_wa_extract.py
git commit -m "feat: parse WhatsApp transcript into filename→timestamp map"
```

---

### Task 2: Date-order detection

**Files:**
- Modify: `wa_extract.py`
- Test: `tests/test_wa_extract.py`

**Interfaces:**
- Consumes: nothing from other tasks.
- Produces: `detect_date_order(text: str) -> str` — returns `"dmy"` or `"mdy"`. Scans the first two numeric date components across all matched lines; if any first component > 12 → `"dmy"`, else if any second component > 12 → `"mdy"`, else default `"dmy"`.

- [ ] **Step 1: Write the failing test**

```python
def test_detect_date_order_daysfirst():
    # 15 in first position can only be a day
    text = "[15/03/2024, 14:20:33] Alice: IMG-1.jpg (file attached)\n"
    assert wa_extract.detect_date_order(text) == "dmy"


def test_detect_date_order_monthfirst():
    # 15 in second position can only be a day → first is month
    text = "[03/15/2024, 14:20:33] Alice: IMG-1.jpg (file attached)\n"
    assert wa_extract.detect_date_order(text) == "mdy"


def test_detect_date_order_ambiguous_defaults_dmy():
    text = "[03/04/2024, 14:20:33] Alice: IMG-1.jpg (file attached)\n"
    assert wa_extract.detect_date_order(text) == "dmy"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_wa_extract.py -k detect_date_order -v`
Expected: FAIL — `AttributeError: ... has no attribute 'detect_date_order'`

- [ ] **Step 3: Write minimal implementation**

```python
def detect_date_order(text):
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_wa_extract.py -k detect_date_order -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add wa_extract.py tests/test_wa_extract.py
git commit -m "feat: best-effort date-order detection"
```

---

### Task 3: Collision-free target filename

**Files:**
- Modify: `wa_extract.py`
- Test: `tests/test_wa_extract.py`

**Interfaces:**
- Consumes: nothing from other tasks.
- Produces: `target_name(original: str, ts: datetime | None, taken: set[str]) -> str` — returns the output filename. If `ts` is given, base is `YYYY-MM-DD_HHMMSS` + lowercased extension of `original`; if `ts` is `None`, base is `original`'s basename. On collision with a name already in `taken`, insert `_2`, `_3`, … before the extension. The function adds the returned name to `taken`.

- [ ] **Step 1: Write the failing test**

```python
def test_target_name_timestamped():
    taken = set()
    name = wa_extract.target_name("IMG-1.JPG", datetime(2024, 3, 15, 14, 20, 33), taken)
    assert name == "2024-03-15_142033.jpg"
    assert "2024-03-15_142033.jpg" in taken


def test_target_name_collision_suffix():
    taken = set()
    ts = datetime(2024, 3, 15, 14, 20, 33)
    a = wa_extract.target_name("a.jpg", ts, taken)
    b = wa_extract.target_name("b.jpg", ts, taken)
    assert a == "2024-03-15_142033.jpg"
    assert b == "2024-03-15_142033_2.jpg"


def test_target_name_fallback_original_when_no_timestamp():
    taken = set()
    name = wa_extract.target_name("sub/dir/PHOTO.png", None, taken)
    assert name == "PHOTO.png"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_wa_extract.py -k target_name -v`
Expected: FAIL — `AttributeError: ... has no attribute 'target_name'`

- [ ] **Step 3: Write minimal implementation**

```python
import os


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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_wa_extract.py -k target_name -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add wa_extract.py tests/test_wa_extract.py
git commit -m "feat: collision-free timestamped target filenames"
```

---

### Task 4: `extract` orchestrator over a real zip

**Files:**
- Modify: `wa_extract.py`
- Test: `tests/test_wa_extract.py`

**Interfaces:**
- Consumes: `parse_transcript`, `detect_date_order`, `target_name`, `MEDIA_EXTS`.
- Produces: `extract(zip_path: str | os.PathLike, out_dir: str | os.PathLike) -> int` — copies every media entry into `out_dir` (created if absent), returns the count copied. Locates the first `.txt` entry as the transcript; if none, copies all media using original names. Media detected by lowercased extension in `MEDIA_EXTS`. Raises a clear exception on a bad zip.

- [ ] **Step 1: Write the failing test**

```python
import io
import zipfile
from pathlib import Path


def _make_zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    buf.seek(0)
    return buf


def test_extract_renames_and_skips_nonmedia(tmp_path):
    transcript = (
        "[15/03/2024, 14:20:33] Alice: IMG-1.jpg (file attached)\n"
        "[16/03/2024, 09:05:10] Bob: VID-2.mp4 (file attached)\n"
    )
    zbuf = _make_zip({
        "_chat.txt": transcript,
        "IMG-1.jpg": b"fake-image-bytes",
        "VID-2.mp4": b"fake-video-bytes",
        "contacts.vcf": b"ignore me",
    })
    zpath = tmp_path / "chat.zip"
    zpath.write_bytes(zbuf.read())
    out = tmp_path / "out"

    count = wa_extract.extract(zpath, out)

    assert count == 2
    names = sorted(p.name for p in out.iterdir())
    assert names == ["2024-03-15_142033.jpg", "2024-03-16_090510.mp4"]
    assert (out / "2024-03-15_142033.jpg").read_bytes() == b"fake-image-bytes"


def test_extract_unreferenced_media_keeps_original_name(tmp_path):
    zbuf = _make_zip({
        "_chat.txt": "[15/03/2024, 14:20:33] Alice: hi (no media)\n",
        "STICKER.webp": b"sticker",
    })
    zpath = tmp_path / "chat.zip"
    zpath.write_bytes(zbuf.read())
    out = tmp_path / "out"

    count = wa_extract.extract(zpath, out)

    assert count == 1
    assert (out / "STICKER.webp").read_bytes() == b"sticker"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_wa_extract.py -k extract -v`
Expected: FAIL — `AttributeError: ... has no attribute 'extract'`

- [ ] **Step 3: Write minimal implementation**

```python
import zipfile
from pathlib import Path


def extract(zip_path, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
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
            if ext not in MEDIA_EXTS:
                continue
            basename = os.path.basename(name)
            ts = ts_map.get(basename)
            out_name = target_name(name, ts, taken)
            with zf.open(name) as src:
                (out_dir / out_name).write_bytes(src.read())
            count += 1
    return count
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_wa_extract.py -k extract -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add wa_extract.py tests/test_wa_extract.py
git commit -m "feat: extract orchestrator copies media from export zip"
```

---

### Task 5: CLI entrypoint

**Files:**
- Modify: `wa_extract.py`
- Test: `tests/test_wa_extract.py`

**Interfaces:**
- Consumes: `extract`.
- Produces: `main(argv: list[str] | None = None) -> int` — argparse CLI with positional `zip_path` and `-o/--output` (default `media`). Prints a summary (`Copied N files to <out>`). Returns process exit code (0 success, non-zero on error). Module runs `sys.exit(main())` under `__main__`.

- [ ] **Step 1: Write the failing test**

```python
def test_main_end_to_end(tmp_path, capsys):
    transcript = "[15/03/2024, 14:20:33] Alice: IMG-1.jpg (file attached)\n"
    zbuf = _make_zip({"_chat.txt": transcript, "IMG-1.jpg": b"x"})
    zpath = tmp_path / "chat.zip"
    zpath.write_bytes(zbuf.read())
    out = tmp_path / "out"

    rc = wa_extract.main([str(zpath), "-o", str(out)])

    assert rc == 0
    assert (out / "2024-03-15_142033.jpg").exists()
    captured = capsys.readouterr()
    assert "Copied 1" in captured.out


def test_main_bad_zip_returns_nonzero(tmp_path, capsys):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip")
    rc = wa_extract.main([str(bad), "-o", str(tmp_path / "out")])
    assert rc != 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_wa_extract.py -k main -v`
Expected: FAIL — `AttributeError: ... has no attribute 'main'`

- [ ] **Step 3: Write minimal implementation**

```python
import argparse
import sys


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
    args = parser.parse_args(argv)
    try:
        count = extract(args.zip_path, args.output)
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_wa_extract.py -v`
Expected: PASS (all tests)

- [ ] **Step 5: Commit**

```bash
git add wa_extract.py tests/test_wa_extract.py
git commit -m "feat: argparse CLI entrypoint"
```

---

### Task 6: Usage docs

**Files:**
- Create: `README.md`

**Interfaces:** none.

- [ ] **Step 1: Write the README**

```markdown
# WhatsApp Export Media Extractor

Extract all media (images, video, audio) from a WhatsApp group chat.

## Getting the export

On your phone: open the chat → **⋮ / group name → Export chat → Include media**.
You'll get a `.zip`. Transfer it to your computer.

## Usage

    python wa_extract.py chat.zip -o ./out

- `chat.zip` — the WhatsApp export archive (read in place).
- `-o/--output` — destination folder (default `./media`).

Media is copied out renamed by message timestamp, e.g.
`2024-03-15_142033.jpg`. Files WhatsApp couldn't match to a timestamp keep
their original names.

## Requirements

Python 3 (standard library only). No installation needed.

## Running the tests

    pip install pytest
    pytest
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: add README usage guide"
```

---

## Self-Review

**Spec coverage:**
- Reads `.zip` in-place → Task 4 (`zipfile.ZipFile(zip_path)`). ✓
- All media types → `MEDIA_EXTS` in Task 1, used in Task 4. ✓
- Rename by timestamp → Task 3 + Task 4. ✓
- Best-effort date order, day-first default → Task 2. ✓
- Original-name fallback → Task 3 (`ts=None`) + Task 4. ✓
- Collision suffixing → Task 3. ✓
- No `.txt` transcript → still copy all media → Task 4 (`ts_map = {}`). ✓
- Corrupt zip → clear error, non-zero exit → Task 5. ✓
- Pure functions independently tested with synthetic zip → Tasks 1–5. ✓
- CLI `python wa_extract.py chat.zip -o ./out` → Task 5. ✓

**Placeholder scan:** No TBD/TODO; all steps contain real code. ✓

**Type consistency:** `parse_transcript(text, order)`, `detect_date_order(text)`, `target_name(original, ts, taken)`, `extract(zip_path, out_dir)`, `main(argv)`, and `MEDIA_EXTS` are used consistently across tasks. `target_name` mutates `taken` in all call sites. ✓
