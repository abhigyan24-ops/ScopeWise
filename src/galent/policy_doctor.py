"""Static policy auditing helpers aligned with abhigyan24-ops/ScopeWise schema."""

from pathlib import Path
import re
import yaml

from . import config

_GRADE_SPAN_RE = re.compile(
    r"\bgrades?\s*(\d(?:\s*(?:-|to|–)\s*\d|(?:\s*,\s*\d)*\s*(?:,?\s*(?:or|and)\s*\d))*)",
    re.I,
)
_ALL_GRADES_RE = re.compile(r"\ball\s+grades?\b", re.I)
_TIER_RE = re.compile(r"\btier\s*(\d)\b", re.I)
_RUPEE_RE = re.compile(
    r"(?:(?:₹|rs\.?)\s*(\d+(?:,\d+)*(?:\.\d+)?)|(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:rupees?|inr\b))",
    re.I,
)
_SENT_SPLIT_RE = re.compile(r"(?<!\brs)(?<!\.\d)[.!?]\s+", re.I)
_SKIP_PHRASES = ("not reimbursable", "not covered", "example", "percent", "if reimbursed")

_TOPIC_RULES = (
    ("relocation", ("relocat", "moving household", "mover", "transfer")),
    ("training certification", ("train", "course", "certif", "exam fee", "learning", "subscription")),
    ("taxi mileage toll", ("conveyance", "taxi", "cab", "mileage", "own car", "two wheeler", "commut", "toll", "airport transfer")),
    ("train or flight class", ("air_rail", "flight", "fly", "airfare", "train", "rail", "baggage", "business class")),
    ("hotel lodging", ("lodg", "hotel", "accommodation", "per night", "check in", "friends or family", "laundry", "minibar", "spa")),
    ("home office equipment", ("equipment", "chair", "desk", "monitor", "headset", "keyboard", "mouse", "home office")),
    ("health wellness", ("wellness", "health", "gym", "fitness", "spectacle", "sport", "supplement", "preventive")),
    ("internet", ("internet", "broadband", "wifi", "wi-fi", "mobile data", "remote_stipend", "remote stipend")),
    ("meals", ("meal", "food", "lunch", "dinner", "breakfast", "per diem", "client_hosting", "client hosting", "client dinner", "overtime dinner")),
    ("claims", ("claim", "submit", "deadline", "receipt", "approv", "escalat", "reimburs", "payout", "foreign currency", "lost receipt", "dispute", "grievance", "harass")),
)


def _iter_policy_files(policy_dir: str | Path) -> list[Path]:
    p = Path(policy_dir)
    if not p.exists():
        raise FileNotFoundError(f"Policy directory not found: {p}")
    return sorted(p.glob("*.md"))


def _extract_grade_spans(text: str) -> list[set[int]]:
    """Parse 'Grade 1, 2 or 3', 'Grade 4 or 5', 'Grades 1-3', 'Grades 1 to 3', 'Grade 3' -> sets."""
    spans: list[set[int]] = []
    for m in _GRADE_SPAN_RE.finditer(text):
        raw = m.group(1)
        range_m = re.fullmatch(r"(\d)\s*(?:-|to|–)\s*(\d)", raw.strip(), re.I)
        if range_m:
            lo, hi = sorted((int(range_m.group(1)), int(range_m.group(2))))
            spans.append(set(range(lo, hi + 1)))
        else:
            digits = {int(d) for d in re.findall(r"\d", raw)}
            if digits:
                spans.append(digits)
    return spans


def _extract_rupee_values(text: str) -> list[str]:
    return [(m.group(1) or m.group(2)).replace(",", "") for m in _RUPEE_RE.finditer(text)]


def _topic_hint(filename: str, heading: str, sent: str = "") -> str:
    """Map filename/heading/sentence context cleanly to one of the 10 configs/slots.yaml categories."""
    for layer in (f"{filename} {heading}".lower(), sent.lower()):
        for topic, kws in _TOPIC_RULES:
            if any(kw in layer for kw in kws):
                return topic
    return "claims"


def _format_grade_label(grades: list[int]) -> str:
    gs = sorted(set(grades))
    if len(gs) == 1:
        return f"grade {gs[0]}"
    if gs == list(range(gs[0], gs[-1] + 1)):
        return f"grades {gs[0]}-{gs[-1]}"
    return "grades " + ",".join(str(g) for g in gs)


def find_numeric_conflicts(
    policy_dir: str | Path,
    fact_sheet_path: str | Path | None = None,
) -> list[dict]:
    """Detect conflicting rupee caps across policy sentences (and optional YAML fact sheet)."""
    files = _iter_policy_files(policy_dir)
    seen: dict[tuple[str, int, str], list[tuple[str, int, str, str]]] = {}
    full_parts = []

    for fpath in files:
        text = fpath.read_text(encoding="utf-8")
        full_parts.append(text)
        doc_title, heading = fpath.stem, fpath.stem
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("# "):
                doc_title = stripped.lstrip("#").strip()
                heading = doc_title
                continue
            if stripped.startswith("#"):
                heading = stripped.lstrip("#").strip()
                continue
            for sent in _SENT_SPLIT_RE.split(stripped):
                if any(neg in sent.lower() for neg in _SKIP_PHRASES):
                    continue
                grade_spans = _extract_grade_spans(sent)
                tiers = sorted(set(_TIER_RE.findall(sent)))
                rupees = _extract_rupee_values(sent)
                if not rupees:
                    continue
                if not grade_spans and _ALL_GRADES_RE.search(sent):
                    grade_spans = [{1, 2, 3, 4, 5, 6, 7}]
                if len(grade_spans) == 1 and len(rupees) == 1:
                    pairs = [(grade_spans[0], rupees[0])]
                elif len(grade_spans) == len(rupees) > 1:
                    pairs = list(zip(grade_spans, rupees))
                else:
                    pairs = []
                if pairs:
                    topic = _topic_hint(f"{fpath.name} {doc_title}", heading, sent)
                    tier_keys = [f"tier-{t}" for t in tiers] if tiers else ["all"]
                    for span, val in pairs:
                        for g in span:
                            for t_key in tier_keys:
                                seen.setdefault((topic, g, t_key), []).append(
                                    (fpath.name, lineno, val, sent.strip())
                                )

    grouped: dict[tuple[str, str, tuple[tuple[str, int, str, str], ...]], list[int]] = {}
    for (topic, g, t_key), entries in sorted(seen.items()):
        if len({e[2] for e in entries}) > 1:
            sig = (topic, t_key, tuple(sorted(set(entries))))
            grouped.setdefault(sig, []).append(g)

    conflicts: list[dict] = []
    for (topic, t_key, entries_tup), g_list in grouped.items():
        distinct = sorted({e[2] for e in entries_tup})
        g_label = _format_grade_label(g_list)
        conflicts.append({
            "kind": "cross_policy_conflict",
            "topic": topic,
            "scope": f"{g_label}, {t_key}",
            "values": distinct,
            "occurrences": [
                {"file": e[0], "line": e[1], "value": e[2], "text": e[3]}
                for e in entries_tup
            ],
            "detail": f"Conflicting rupee caps {distinct} for {topic} ({g_label}, {t_key}).",
        })

    if fact_sheet_path is not None:
        fs = yaml.safe_load(Path(fact_sheet_path).read_text(encoding="utf-8"))
        combined = "\n".join(full_parts)
        for fact in fs.get("facts", []):
            if fact.get("scope"):
                continue
            val = str(fact["value"])
            if val not in combined:
                conflicts.append({
                    "kind": "missing_fact_value",
                    "topic": fact.get("topic", ""),
                    "fact_id": fact["id"],
                    "values": [val],
                    "detail": f"Fact {fact['id']} expects value {val}, not found in {policy_dir}.",
                })

    return conflicts


def find_gap_patterns(
    policy_dir: str | Path,
    slots_path: str | Path | None = None,
) -> list[dict]:
    """Verify every slots.yaml category, grade/tier requirement, table ban, and exclusion rule."""
    files = _iter_policy_files(policy_dir)
    slots_cfg = (
        config.load("slots")
        if slots_path is None
        else yaml.safe_load(Path(slots_path).read_text(encoding="utf-8"))
    )
    categories = slots_cfg.get("categories", {})

    file_texts = {f.name: f.read_text(encoding="utf-8") for f in files}
    combined_lower = "\n".join(file_texts.values()).lower()
    gaps: list[dict] = []

    for cat, spec in categories.items():
        keywords = [kw.lower() for kw in spec.get("keywords", [])]
        matched_files = [
            name for name, txt in file_texts.items()
            if any(kw in txt.lower() for kw in keywords)
        ]
        if not matched_files:
            gaps.append({
                "kind": "missing_category",
                "category": cat,
                "file": None,
                "detail": f"No policy file covers keywords for category '{cat}'.",
            })
            continue

        cat_text = "\n".join(file_texts[n] for n in matched_files)
        cat_low = cat_text.lower()
        requires = spec.get("requires", [])
        if "grade" in requires and not (_extract_grade_spans(cat_text) or _ALL_GRADES_RE.search(cat_text)):
            gaps.append({
                "kind": "missing_grade_rules",
                "category": cat,
                "file": ", ".join(matched_files),
                "detail": f"Category '{cat}' requires grade, but no grade rule was found.",
            })
        if "city_tier" in requires:
            missing_tiers = [t for t in ("1", "2", "3") if f"tier {t}" not in cat_low]
            if missing_tiers:
                gaps.append({
                    "kind": "missing_city_tiers",
                    "category": cat,
                    "file": ", ".join(matched_files),
                    "detail": f"Category '{cat}' requires city_tier, missing Tier(s) {missing_tiers}.",
                })

    for name, txt in file_texts.items():
        if re.search(r"^\|.+\|$", txt, re.M):
            gaps.append({
                "kind": "markdown_table_present",
                "category": "formatting",
                "file": name,
                "detail": f"{name} contains a markdown pipe table; prose rules are required.",
            })

    if "not covered" not in combined_lower and "not reimbursable" not in combined_lower:
        gaps.append({
            "kind": "missing_exclusions",
            "category": "overview",
            "file": None,
            "detail": "No explicit non-covered/non-reimbursable exclusions found.",
        })

    return gaps
