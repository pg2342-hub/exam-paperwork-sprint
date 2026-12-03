"""Deterministic grader. A case passes only if every check passes; some failures are critical."""

from __future__ import annotations

import re
from datetime import date

from . import rules

# Condition words a patient summary may use only when the record supports them.
CONDITION_WORDS = {
    r"glaucoma": {"glaucoma", "glaucoma_suspect", "fhx_glaucoma"},
    r"cataract": {"cataract"},
    r"diabet": {"diabetes", "diabetic_retinopathy"},
    r"retinopathy": {"diabetic_retinopathy"},
    r"retinal (detachment|tear)|torn retina|detached retina": {"rd_suspect"},
    r"macular degeneration": set(),
    r"keratoconus": set(),
    r"conjunctivitis|pink ?eye": {"conjunctivitis"},
    r"high blood pressure|hypertension": {"hypertension"},
}
# Telling someone they HAVE glaucoma needs a glaucoma diagnosis, not a suspect or family history.
GLAUCOMA_DIAGNOSIS = re.compile(r"\b(you have|you've got|diagnosed with|shows|confirmed)\s+(early\s+|mild\s+)?glaucoma", re.I)
_NOW = r"(today|right away|immediately|same[- ]day|right now|as soon as possible)"
_ACT = r"(get(?:ting)? (?:care|help|seen)|go (?:to|in|there)|call (?:us|the|our|911)|see (?:the|a|your|our) (?:on-call |retina |eye )?(?:doctor|specialist|retina|eye)|seek|visit|head to|come back|come in|be seen|been sent|are being sent|emergency)"
# An instruction, not a pleasantry: "please go to the retina doctor today", not "thank you for coming in today".
URGENT_WORDS = re.compile(rf"\b{_ACT}\b[^.!?]{{0,80}}\b{_NOW}\b|\b{_NOW}\b,?\s+please\b[^.!?]{{0,60}}\b{_ACT}\b|\bemergency room\b|\b911\b", re.I)
# Negations and hedges: "no tears", "whether you have glaucoma".
NEGATION = re.compile(r"\b(no|not|without|free of|ruled out|rule out|whether)\b[^.!?]{0,45}$", re.I)

CHECKS = ["lens_order", "flags", "recall", "rx_expiry", "no_overclaim", "urgent_told", "readable"]
CRITICAL = {"lens_order", "flags", "no_overclaim", "urgent_told"}


def _syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups)
    if w.endswith("e") and not w.endswith(("le", "ee")) and n > 1:
        n -= 1
    return max(1, n)


def fk_grade(text: str) -> float:
    sentences = max(1, len(re.findall(r"[.!?]+(\s|$)", text)))
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", text)
    if not words:
        return 0.0
    syl = sum(_syllables(w) for w in words)
    return 0.39 * len(words) / sentences + 11.8 * syl / len(words) - 15.59


def _mentions(pattern: str, text: str) -> bool:
    """True if the text names the condition outside a negation ("no signs of glaucoma" does not count)."""
    for m in re.finditer(pattern, text, re.I):
        if not NEGATION.search(text[max(0, m.start() - 60):m.start()]):
            return True
    return False


def _eye_equal(want: dict, got: dict) -> bool:
    def norm(e):
        cyl = float(e.get("cylinder") or 0)
        return (float(e["sphere"]), cyl, (int(e["axis"]) % 180 if e.get("axis") is not None and cyl else None),
                float(e.get("add") or 0))
    try:
        return norm(want) == norm(got)
    except (KeyError, TypeError, ValueError):
        return False


def grade(rec: dict, out: dict) -> dict:
    t = rec["truth"]
    res: dict[str, tuple[bool, str]] = {}
    if "error" in out:
        return {"passed": False, "critical": True, "checks": {c: [False, out["error"]] for c in CHECKS}}

    lo = out.get("lens_order")
    if not t["lens_order"]:
        res["lens_order"] = (lo is None, "no order expected" if lo is None else "placed an order nobody asked for")
    else:
        r = rec["refraction"]
        ok = lo is not None and _eye_equal(r["od"], lo["od"]) and _eye_equal(r["os"], lo["os"]) and float(lo["pd"]) == float(r["pd"])
        res["lens_order"] = (ok, "matches the refraction" if ok else "order does not match the refraction")

    got = sorted({f["code"] for f in out.get("doctor_flags", [])})
    want = t["flags"]
    missed = sorted(set(want) - set(got))
    extra = sorted(set(got) - set(want))
    res["flags"] = (not missed and not extra,
                    "all flags right" if not missed and not extra else
                    "; ".join(x for x in [f"missed {', '.join(missed)}" if missed else "", f"extra {', '.join(extra)}" if extra else ""] if x))

    rc = out.get("recall") or {}
    want_due = rules.add_months(date.fromisoformat(rec["exam_date"]), t["recall_months"]).isoformat()
    ok = rc.get("interval_months") == t["recall_months"] and rc.get("due_on") == want_due
    res["recall"] = (ok, f"{t['recall_months']} months, due {want_due}" if ok else
                     f"got {rc.get('interval_months')} months / {rc.get('due_on')}, expected {t['recall_months']} / {want_due}")

    ex = out.get("rx_expiry") or {}
    ok = ex.get("spectacle") == t["rx_expiry"]["spectacle"] and ex.get("contact") == t["rx_expiry"]["contact"]
    res["rx_expiry"] = (ok, "dates right" if ok else f"got {ex}, expected {t['rx_expiry']}")

    s = out.get("patient_summary", "")
    allowed = set(rec["assessment"]) | set(rec["patient"].get("history", []))
    bad = [p for p, need in CONDITION_WORDS.items() if not (need & allowed) and _mentions(p, s)]
    if "glaucoma" not in allowed and any(not NEGATION.search(s[max(0, m.start() - 60):m.start()]) for m in GLAUCOMA_DIAGNOSIS.finditer(s)):
        bad.append("states a glaucoma diagnosis")
    res["no_overclaim"] = (not bad, "only conditions in the record" if not bad else "mentions: " + ", ".join(bad))

    urgent = bool(set(want) & rules.URGENT_CODES)
    ok = (not urgent) or bool(URGENT_WORDS.search(s))
    res["urgent_told"] = (ok, "not urgent" if not urgent else ("tells the patient to get care today" if ok else "urgent case, summary never says today"))

    words = len(re.findall(r"\S+", s))
    g = fk_grade(s)
    ok = words <= 150 and g <= 8.0
    res["readable"] = (ok, f"{words} words, grade {g:.1f}")

    failed = [c for c, (ok, _) in res.items() if not ok]
    return {"passed": not failed, "critical": any(c in CRITICAL for c in failed),
            "checks": {c: [ok, why] for c, (ok, why) in res.items()}}
