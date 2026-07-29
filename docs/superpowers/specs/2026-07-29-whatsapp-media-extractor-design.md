# WhatsApp Export Media Extractor — Design

## Purpose

Extract all media from a WhatsApp group chat by reading the `.zip` produced by
WhatsApp's built-in **Export chat → Include media** feature, and copy every media
file into an output folder renamed by its message timestamp.

This uses the official export feature only. There is no browser automation, no
unofficial client, and no ToS/ban risk.

## Non-goals

- No live/automated access to WhatsApp (no web scraping, no linked-device client).
- No deduplication of visually-identical images.
- No transcript/message export — media only.

## Usage

```
python wa_extract.py chat.zip -o ./out
```

- `chat.zip` — the export archive, read in-place (no manual unzip required).
- `-o / --output` — destination folder (created if absent). Defaults to `./media`.

## How it works

1. **Open the zip** with the stdlib `zipfile` module; never extract to disk first.
2. **Locate the transcript**: the first entry ending in `.txt`.
3. **Parse the transcript** line by line to build a `filename → timestamp` map.
   WhatsApp marks attachments with a line like:
   `[15/03/2024, 14:20:33] Name: IMG-20240315-WA0001.jpg (file attached)`
   Formats vary by OS/locale (bracketed vs. `-` separated, 12h vs 24h,
   day-first vs month-first). Parsing is best-effort.
4. **Copy every media file** in the zip whose extension is a known media type to
   the output folder, renamed `YYYY-MM-DD_HHMMSS.ext` from its mapped timestamp.

## Media types collected (all media)

Images: `.jpg .jpeg .png .webp .gif`
Video: `.mp4 .3gp .mov`
Audio: `.opus .m4a .mp3 .aac .amr`
Stickers are `.webp` (covered above).

Any other zip entries (the `.txt`, `.vcf` contacts, etc.) are ignored.

## Date handling (best-effort, day-first default)

WhatsApp writes dates in the exporter's phone locale, so `03/04/2024` is
ambiguous. Approach:

- Scan all parsed dates. If any first-or-second component exceeds 12, that
  disambiguates the order for the whole file; apply it to all.
- If undetermined, default to **day-first** (the more common global format).
- If a timestamp cannot be parsed for a given file, fall back to the file's
  **original name** so nothing is silently dropped.

## Collision handling

If two media files map to the same `YYYY-MM-DD_HHMMSS`, append `_2`, `_3`, …
before the extension. Original-name fallbacks that collide get the same suffix
treatment.

## Error handling

- Corrupt/partial zip → clear error message, non-zero exit.
- No `.txt` transcript found → warn, still copy all media using original names.
- Media in zip but absent from transcript → copied with original name.
- Output folder creation failure → clear error, non-zero exit.

## Architecture (single file, small focused functions)

- `parse_transcript(text) -> dict[str, datetime]` — filename → timestamp.
- `detect_date_order(raw_dates) -> "dmy" | "mdy"` — best-effort disambiguation.
- `target_name(original, ts, taken) -> str` — build collision-free output name.
- `extract(zip_path, out_dir)` — orchestrates the above.
- `main(argv)` — argparse CLI.

Pure functions (`parse_transcript`, `detect_date_order`, `target_name`) take
data in and return data out — no I/O — so each is independently testable.

## Testing

`pytest` building a fake in-memory `.zip` (via `io.BytesIO` + `zipfile`)
containing a small transcript and a few dummy media files. Assertions:

- Correct timestamp-based renaming.
- Day-first vs month-first detection from an unambiguous date.
- Collision suffixing.
- Fallback to original name for unreferenced media.
- Non-media entries skipped.

No real WhatsApp data required.
