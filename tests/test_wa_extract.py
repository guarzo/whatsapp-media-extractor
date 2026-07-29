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
