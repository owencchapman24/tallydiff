"""Preflight checks shared by saved mapping profiles and review sessions."""


def utf8_size(text: str, *, stop_after: int | None = None) -> int:
    """Count encoded bytes in chunks. Stop at a lower bound once over budget."""
    if text.isascii() or (stop_after is not None and len(text) > stop_after):
        return len(text)
    size = 0
    chunk = 16_384
    for start in range(0, len(text), chunk):
        size += len(text[start : start + chunk].encode("utf-8"))
        if stop_after is not None and size > stop_after:
            break
    return size


def exceeds_json_depth(text: str, limit: int) -> bool:
    """Count containers outside strings. Leave syntax validation to the decoder."""
    depth = 0
    quoted = escaped = False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "[{":
            depth += 1
            if depth > limit:
                return True
        elif char in "]}":
            depth -= 1
    return False
