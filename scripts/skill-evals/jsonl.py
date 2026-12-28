"""One reader for JSON-lines text."""


def lines(text: str) -> list[str]:
    # str.splitlines() also cuts at U+2028, U+2029 and U+0085, which JSON allows inside a string
    return [x for x in text.split("\n") if x.strip()]
