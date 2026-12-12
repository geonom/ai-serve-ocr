"""The pure rules (ocr_plugin/rules.py): what a request may carry, and how recognized boxes become lines of text."""
import base64

import pytest

from ocr_plugin import rules

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 16
JPEG = b"\xff\xd8\xff\xe0" + b"\0" * 16


def b64(raw):
    return base64.b64encode(raw).decode()


def test_images_are_decoded_and_checked():
    assert rules.images({"images_base64": [b64(PNG), "data:image/jpeg;base64," + b64(JPEG)]}) == [PNG, JPEG]


@pytest.mark.parametrize("body,says", [
    ({}, "images_base64"), ({"images_base64": []}, "images_base64"), ({"images_base64": "x"}, "images_base64"),
    ({"images_base64": ["%%%"]}, "base64"), ({"images_base64": [b64(b"%PDF-1.7 ...")]}, "PNG, JPEG"),
    ({"images_base64": [b64(PNG)] * (rules.MAX_IMAGES + 1)}, "at most")])
def test_refused(body, says):
    with pytest.raises(rules.RequestError, match=says):
        rules.images(body)


def box(x, y, w=100, h=20):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


def test_boxes_on_one_row_become_one_line_left_to_right_rows_top_to_bottom():
    found = [(box(300, 101), "€ 47,90", 0.99), (box(10, 100), "Material:", 0.98),
             (box(10, 50), "Rechnung", 0.99), (box(10, 150), "Summe", 0.97)]
    assert rules.lines_to_text(found) == "Rechnung\nMaterial: € 47,90\nSumme"


def test_unsure_boxes_are_left_out_and_nothing_found_is_empty():
    assert rules.lines_to_text([(box(0, 0), "rauschen", 0.2), (box(0, 40), "Text", 0.9)]) == "Text"
    assert rules.lines_to_text([]) == ""
