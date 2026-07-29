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
