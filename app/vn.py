"""Tiện ích tiếng Việt: đọc số thành chữ (cho "Bằng chữ" khi in) và định dạng tiền."""

_ONES = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def _read_group(n: int, full: bool) -> str:
    """Đọc nhóm 3 chữ số (0..999). full=True khi không phải nhóm cao nhất."""
    h, t, u = n // 100, (n // 10) % 10, n % 10
    out = []
    if h > 0:
        out.append(f"{_ONES[h]} trăm")
    elif full and n > 0:
        out.append("không trăm")
    if t == 0 and u == 0:
        return " ".join(out)
    if t == 0:
        if out:
            out.append("lẻ")
        out.append(_ONES[u])
        return " ".join(out)
    if t == 1:
        out.append("mười")
    else:
        out.append(f"{_ONES[t]} mươi")
    if u == 0:
        pass
    elif u == 1 and t > 1:
        out.append("mốt")
    elif u == 5 and t > 0:
        out.append("lăm")
    elif u == 4 and t > 1:
        out.append("tư")
    else:
        out.append(_ONES[u])
    return " ".join(out)


_SCALE = ["", "nghìn", "triệu", "tỷ", "nghìn tỷ"]


def number_to_words(value) -> str:
    """Chuyển số nguyên dương thành chữ tiếng Việt, kết thúc bằng 'đồng'."""
    n = int(round(float(value or 0)))
    if n < 0:
        return "Âm " + number_to_words(-n)
    if n == 0:
        return "Không đồng"
    groups = []
    while n > 0:
        groups.append(n % 1000)
        n //= 1000
    if len(groups) > len(_SCALE):
        raise ValueError("Số quá lớn")
    parts = []
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if g == 0:
            continue
        full = i != len(groups) - 1
        text = _read_group(g, full)
        if _SCALE[i]:
            text += " " + _SCALE[i]
        parts.append(text)
    s = " ".join(parts).strip()
    s = s[0].upper() + s[1:] + " đồng"
    return s


def fmt_money(value) -> str:
    """Định dạng 1234567 -> '1.234.567' (kiểu Việt Nam)."""
    try:
        n = int(round(float(value or 0)))
    except (TypeError, ValueError):
        return str(value)
    return f"{n:,}".replace(",", ".")


if __name__ == "__main__":
    for v in [632401000, 577729000, 1892654000, 920000000, 0, 1000001, 2037158000]:
        print(v, "->", number_to_words(v))
