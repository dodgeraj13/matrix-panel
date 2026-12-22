"""A 3x5 pixel font, built in so text looks the same everywhere and needs no
font files. Each glyph is five rows; each digit is a 3-bit row (4 = left)."""

import unicodedata

GLYPHS = {
    "0": "75557", "1": "26227", "2": "71747", "3": "71717", "4": "55711",
    "5": "74717", "6": "74757", "7": "71111", "8": "75757", "9": "75717",
    "A": "25755", "B": "65656", "C": "34443", "D": "65556", "E": "74647",
    "F": "74644", "G": "34553", "H": "55755", "I": "72227", "J": "11152",
    "K": "55655", "L": "44447", "M": "57755", "N": "65555", "O": "25552",
    "P": "65644", "Q": "25573", "R": "65655", "S": "34216", "T": "72222",
    "U": "55557", "V": "55552", "W": "55775", "X": "55255", "Y": "55222",
    "Z": "71247",
    " ": "00000", ".": "00002", ",": "00024", ":": "02020", "!": "22202",
    "?": "61202", "-": "00700", "'": "22000", '"': "55000", "/": "11244",
    "%": "51245", "+": "02720", "(": "12221", ")": "42224", "&": "25253",
    "#": "57575", "=": "07070", "_": "00007", "°": "75700",
    "↑": "27222", "↓": "22272", "▲": "02700", "▼": "07200",
    "$": "36236", "<": "12421", ">": "42124", "*": "05250", "@": "25743",
    ";": "02024", "[": "64446", "]": "31113",
}


def clean(text):
    """Upper-case and strip accents so names like 'Beyoncé' stay readable."""
    out = []
    for ch in unicodedata.normalize("NFD", str(text).upper()):
        if unicodedata.combining(ch):
            continue
        out.append(ch if ch in GLYPHS else "?")
    return "".join(out)


def width(text, scale=1):
    return max(0, len(clean(text)) * 4 * scale - scale)


def draw(d, x, y, text, color, scale=1):
    """Draw text on a PIL ImageDraw with its top-left corner at (x, y)."""
    for ch in clean(text):
        for row, bits in enumerate(GLYPHS[ch]):
            for col in range(3):
                if int(bits) & (4 >> col):
                    px, py = x + col * scale, y + row * scale
                    d.rectangle((px, py, px + scale - 1, py + scale - 1), fill=color)
        x += 4 * scale


def centered(d, y, text, color, scale=1, size=64):
    draw(d, max(0, (size - width(text, scale)) // 2), y, text, color, scale)


def wrap(text, chars):
    """Split into lines of at most `chars`, breaking long words."""
    lines, line = [], ""
    for word in clean(text).split():
        while len(word) > chars:
            if line:
                lines.append(line)
                line = ""
            lines.append(word[:chars])
            word = word[chars:]
        joined = (line + " " + word).strip()
        if len(joined) <= chars:
            line = joined
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines
