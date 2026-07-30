# WhatsApp Export Media Extractor

Extract all media (images, video, audio) from a WhatsApp group chat.

## Getting the export

On your phone: open the chat → **⋮ / group name → Export chat → Include media**.
You'll get a `.zip`. Transfer it to your computer.

## Usage

    python wa_extract.py chat.zip -o ./out

- `chat.zip` — the WhatsApp export archive (read in place).
- `-o/--output` — destination folder (default `./media`).
- `--images-only` — copy still images only (jpg/png/webp/gif), skipping video and audio.
- `--no-preserve-time` — leave output file dates at extraction time instead of the message timestamp.

Media is copied out renamed by message timestamp, e.g.
`2024-03-15_142033.jpg`. Files WhatsApp couldn't match to a timestamp keep
their original names.

Each file's modification date is also set to its message timestamp (so the
files sort and display by the real date in your file manager); pass
`--no-preserve-time` to skip this. Note that WhatsApp strips EXIF (camera
model, GPS, capture time) from images when they are sent, so that data is
already gone from the export and cannot be recovered.

## Requirements

Python 3 (standard library only). No installation needed.

## Running the tests

    pip install pytest
    pytest
