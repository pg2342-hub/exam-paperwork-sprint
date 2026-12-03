"""Clinic rules the pipeline applies in code, not in the model.

Every rule here is a policy setting a clinic would confirm in week 1 of the sprint.
Defaults and their sources are in spec/SPEC.md section 4.
"""

from __future__ import annotations

import calendar
import re
from datetime import date

# Recall defaults (follow the American Optometric Association's published schedule).
RECALL_ADULT_MONTHS = 24  # ages 18 to 64, no risk factors
RECALL_AT_RISK_MONTHS = 12  # 65 and over, under 18, contact lens wearers, or any risk factor
AT_RISK_CODES = {"diabetes", "fhx_glaucoma", "glaucoma_suspect", "high_myopia", "hypertension"}

# Prescription expiry (clinic policy; contact lens minimum set by the FTC Contact Lens Rule).
SPECTACLE_RX_MONTHS = 24  # clinic policy, varies by state
CONTACT_RX_MONTHS = 12

IOP_LIMIT = 21  # mmHg; above this in either eye, the doctor gets a follow-up flag

FLAG_CODES = ("IOP_HIGH", "RETINA_URGENT", "DILATION_DECLINED", "REFERRAL_ORDERED")
URGENT_CODES = {"RETINA_URGENT"}


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y += d.year
    m += 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def at_risk(record: dict) -> bool:
    age = record["patient"]["age"]
    codes = set(record["patient"].get("history", [])) | set(record.get("assessment", []))
    contact_lens = record.get("rx_issued") in ("contact", "spectacle+contact") or record.get("visit_type") == "contact_lens"
    return age < 18 or age >= 65 or contact_lens or bool(codes & AT_RISK_CODES)


def default_recall_months(record: dict) -> int:
    return RECALL_AT_RISK_MONTHS if at_risk(record) else RECALL_ADULT_MONTHS


def recall_months(record: dict, doctor_return_months: int | None) -> int:
    """The doctor's own return interval wins; otherwise the default schedule."""
    if doctor_return_months:
        return doctor_return_months
    return default_recall_months(record)


def rx_expiry(record: dict) -> dict:
    exam = date.fromisoformat(record["exam_date"])
    issued = record.get("rx_issued", "none")
    return {
        "spectacle": add_months(exam, SPECTACLE_RX_MONTHS).isoformat() if issued in ("spectacle", "spectacle+contact") else None,
        "contact": add_months(exam, CONTACT_RX_MONTHS).isoformat() if issued in ("contact", "spectacle+contact") else None,
    }


def needs_lens_order(record: dict) -> bool:
    return record.get("rx_issued") in ("spectacle", "spectacle+contact") and bool(record.get("wants_new_glasses"))


def lens_order(record: dict) -> dict | None:
    """Copied field by field from the structured refraction. The model never retypes a number."""
    if not needs_lens_order(record):
        return None
    r = record["refraction"]
    return {"od": dict(r["od"]), "os": dict(r["os"]), "pd": r["pd"]}


def iop_flag(record: dict) -> bool:
    iop = record.get("iop") or {}
    return any((iop.get(eye) or 0) > IOP_LIMIT for eye in ("od", "os"))


_RTC = re.compile(r"\bRTC\s+(\d+)\s*(mo|month|months|wk|week|weeks|yr|year|years)\b", re.I)


def parse_rtc(text: str) -> int | None:
    """Reference parser for the doctor's return-to-clinic note, used only by tests and the grader."""
    m = _RTC.search(text or "")
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2).lower()
    if unit.startswith("w"):
        return max(1, round(n / 4))
    if unit.startswith("y"):
        return n * 12
    return n
