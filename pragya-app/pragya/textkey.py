"""Stable key for a spoken sentence, so pre-recorded audio can be found by its text.

Must match textKey() in ui/js/core.js exactly: djb2 over BMP code points of the trimmed text.
"""


def text_key(text: str) -> str:
    h = 5381
    for ch in " ".join(text.split()):
        c = ord(ch)
        if c > 0xFFFF:  # skip emoji and other non-BMP characters
            continue
        h = ((h * 33) ^ c) & 0xFFFFFFFF
    return f"{h:08x}"
