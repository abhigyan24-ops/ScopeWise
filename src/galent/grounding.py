"""Parse the reply tag and check that an answer is supported by the retrieved excerpts."""
import re

TAG = re.compile(r"\s*\[(ANSWER|CLARIFY|REFUSE|HANDOFF)\]\s*(.*)", re.S)
CITE = re.compile(r"\[([a-z0-9_]+-\d{3})\]")


def parse_tag(text):
    m = TAG.match(text or "")
    if m:
        return m.group(1).lower(), m.group(2).strip()
    return "answer", (text or "").strip()      # untagged is treated as an answer and must pass grounding


def norm(s):
    s = re.sub(r"(?<=\d),(?=\d)", "", s)       # 1,000 -> 1000
    return s.lower().replace("\u20b9", "")


def numbers(s):
    return set(re.findall(r"\d+(?:\.\d+)?", norm(CITE.sub("", s))))


def grounded(text, chunks, allowed_text=""):
    """True if every citation is a retrieved chunk and every number appears in the excerpts
    (or in what the user said)."""
    ids = {c["id"] for c in chunks}
    cites = set(CITE.findall(text))
    if not cites or not cites <= ids:
        return False
    support = numbers(" ".join(c["text"] for c in chunks)) | numbers(allowed_text)
    return numbers(text) <= support
