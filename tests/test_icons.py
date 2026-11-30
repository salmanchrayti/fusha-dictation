from io import BytesIO

from PIL import Image

from fusha_dictation.icons import icon_ico_bytes, make_icon
from fusha_dictation.states import State


def test_branded_icon_is_rgba_and_square():
    image = make_icon(State.READY.color, 64)
    assert image.mode == "RGBA"
    assert image.size == (64, 64)
    assert image.getbbox() is not None


def test_icon_ico_contains_multiple_windows_sizes():
    payload = icon_ico_bytes(State.READY.color)
    with Image.open(BytesIO(payload)) as icon:
        sizes = set(icon.info.get("sizes", set()))
    assert {(16, 16), (32, 32), (48, 48), (256, 256)}.issubset(sizes)
