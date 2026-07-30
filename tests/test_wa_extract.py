from datetime import datetime
import io
import zipfile
from pathlib import Path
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


def test_parse_transcript_ios_lrm_marks():
    # iOS "Export chat" prefixes lines and the <attached:> filename with
    # invisible bidi marks (U+200E LRM shown here as ‎).
    text = (
        "‎[15/03/2024, 14:20:33] Alice: "
        "‎<attached: 00000042-PHOTO-2024-03-15-14-20-33.jpg>\n"
    )
    result = wa_extract.parse_transcript(text, order="dmy")
    assert result == {
        "00000042-PHOTO-2024-03-15-14-20-33.jpg": datetime(2024, 3, 15, 14, 20, 33),
    }
    # filename key must be clean of any embedded bidi marks
    assert all("‎" not in k and "‏" not in k for k in result)


def test_detect_date_order_ios_lrm_prefix():
    text = "‎[15/03/2024, 14:20:33] Alice: ‎<attached: a.jpg>\n"
    assert wa_extract.detect_date_order(text) == "dmy"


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


def test_extract_sets_file_mtime_to_message_timestamp(tmp_path):
    transcript = "[15/03/2024, 14:20:33] Alice: IMG-1.jpg (file attached)\n"
    zbuf = _make_zip({"_chat.txt": transcript, "IMG-1.jpg": b"image"})
    zpath = tmp_path / "chat.zip"
    zpath.write_bytes(zbuf.read())
    out = tmp_path / "out"

    wa_extract.extract(zpath, out)

    dest = out / "2024-03-15_142033.jpg"
    expected = datetime(2024, 3, 15, 14, 20, 33).timestamp()
    assert dest.stat().st_mtime == expected


def test_extract_no_preserve_time_leaves_mtime_alone(tmp_path):
    transcript = "[15/03/2024, 14:20:33] Alice: IMG-1.jpg (file attached)\n"
    zbuf = _make_zip({"_chat.txt": transcript, "IMG-1.jpg": b"image"})
    zpath = tmp_path / "chat.zip"
    zpath.write_bytes(zbuf.read())
    out = tmp_path / "out"

    wa_extract.extract(zpath, out, preserve_time=False)

    dest = out / "2024-03-15_142033.jpg"
    message_epoch = datetime(2024, 3, 15, 14, 20, 33).timestamp()
    # mtime should be "now" (extraction time), not the old message time
    assert dest.stat().st_mtime > message_epoch


def test_extract_images_only_skips_video_and_audio(tmp_path):
    transcript = (
        "[15/03/2024, 14:20:33] Alice: IMG-1.jpg (file attached)\n"
        "[16/03/2024, 09:05:10] Bob: VID-2.mp4 (file attached)\n"
        "[16/03/2024, 09:06:00] Bob: AUD-3.opus (file attached)\n"
    )
    zbuf = _make_zip({
        "_chat.txt": transcript,
        "IMG-1.jpg": b"image",
        "STICKER.webp": b"sticker",
        "VID-2.mp4": b"video",
        "AUD-3.opus": b"audio",
    })
    zpath = tmp_path / "chat.zip"
    zpath.write_bytes(zbuf.read())
    out = tmp_path / "out"

    count = wa_extract.extract(zpath, out, images_only=True)

    assert count == 2
    names = sorted(p.name for p in out.iterdir())
    assert names == ["2024-03-15_142033.jpg", "STICKER.webp"]


def test_main_images_only_flag(tmp_path, capsys):
    transcript = (
        "[15/03/2024, 14:20:33] Alice: IMG-1.jpg (file attached)\n"
        "[16/03/2024, 09:05:10] Bob: VID-2.mp4 (file attached)\n"
    )
    zbuf = _make_zip({
        "_chat.txt": transcript,
        "IMG-1.jpg": b"image",
        "VID-2.mp4": b"video",
    })
    zpath = tmp_path / "chat.zip"
    zpath.write_bytes(zbuf.read())
    out = tmp_path / "out"

    rc = wa_extract.main([str(zpath), "-o", str(out), "--images-only"])

    assert rc == 0
    names = sorted(p.name for p in out.iterdir())
    assert names == ["2024-03-15_142033.jpg"]
    assert "Copied 1" in capsys.readouterr().out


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
