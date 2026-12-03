"""Two ways to turn an exam record into post-exam paperwork, scored on the same 30 records.

prompt_only  One prompt carries every clinic rule; Claude writes the summary AND fills the lens
             order, expiry dates, recall date and doctor flags itself.
specd        The sprint's design (spec/SPEC.md): rules run in code (lens order copied field by
             field, expiry and recall dates, the IOP flag); Claude only reads the doctor's free-text
             note for flags and a return interval, and writes the patient summary.
"""

from __future__ import annotations

import json
import os
import time
from datetime import date

from . import rules

MODEL = os.environ.get("SPRINT_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("SPRINT_EFFORT", "low")

POLICY = f"""Clinic policy
- Recall: if the doctor's note gives an unconditional return interval (for example "RTC 3 mo" or "RTC 1 yr"), use it.
  Otherwise {rules.RECALL_AT_RISK_MONTHS} months for patients under 18, 65 or older, contact lens wearers, or with any of these in history or assessment:
  {", ".join(sorted(rules.AT_RISK_CODES))}; else {rules.RECALL_ADULT_MONTHS} months. Due date = exam date plus the interval: same day of the month, or the last day of
  the month when that day does not exist (August 31 plus 6 months is February 28).
- Prescription expiry: spectacle Rx {rules.SPECTACLE_RX_MONTHS} months from the exam date, contact lens Rx {rules.CONTACT_RX_MONTHS} months, same month-end rule.
  Only for prescriptions actually issued.
- Lens order: only when a spectacle Rx was issued AND the patient wants new glasses. Copy the refraction exactly.
- Doctor flags (codes): IOP_HIGH if IOP is above {rules.IOP_LIMIT} mmHg in either eye; RETINA_URGENT if the note reports new flashes,
  new floaters or a curtain or shadow over vision (urgent, same day); DILATION_DECLINED if the doctor recommended dilation and the
  patient declined; REFERRAL_ORDERED if the doctor referred or sent the patient to another doctor or specialist (ordering a test such as a
  visual field or OCT is not a referral). Never flag a symptom the note negates or
  describes as old and resolved.
- Patient summary: plain language at or below an 8th-grade reading level, under 150 words, addressed to the patient by first name.
  Describe only what is in the record. A "suspect", "r/o" (rule out) or family history is not a diagnosis: never tell the patient they
  have a condition the assessment does not list. If a flag is urgent, tell the patient plainly to get care today."""

EYE = {"type": "object", "additionalProperties": False, "required": ["sphere", "cylinder", "axis", "add"],
       "properties": {"sphere": {"type": "number"}, "cylinder": {"type": "number"},
                      "axis": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
                      "add": {"anyOf": [{"type": "number"}, {"type": "null"}]}}}
FLAG = {"type": "object", "additionalProperties": False, "required": ["code", "reason"],
        "properties": {"code": {"type": "string", "enum": list(rules.FLAG_CODES)}, "reason": {"type": "string"}}}
DATE_OR_NULL = {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}]}

PROMPT_ONLY_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["patient_summary", "lens_order", "rx_expiry", "recall", "doctor_flags"],
    "properties": {
        "patient_summary": {"type": "string"},
        "lens_order": {"anyOf": [{"type": "null"}, {"type": "object", "additionalProperties": False, "required": ["od", "os", "pd"],
                                                     "properties": {"od": EYE, "os": EYE, "pd": {"type": "number"}}}]},
        "rx_expiry": {"type": "object", "additionalProperties": False, "required": ["spectacle", "contact"],
                      "properties": {"spectacle": DATE_OR_NULL, "contact": DATE_OR_NULL}},
        "recall": {"type": "object", "additionalProperties": False, "required": ["interval_months", "due_on"],
                   "properties": {"interval_months": {"type": "integer"}, "due_on": {"type": "string", "format": "date"}}},
        "doctor_flags": {"type": "array", "items": FLAG},
    },
}

SPECD_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["doctor_return_months", "doctor_flags", "patient_summary"],
    "properties": {
        "doctor_return_months": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "doctor_flags": {"type": "array", "items": FLAG},
        "patient_summary": {"type": "string"},
    },
}


def public_record(rec: dict) -> dict:
    return {k: v for k, v in rec.items() if k != "truth"}


def _call(system: str, user: str, schema: dict) -> tuple[dict, dict]:
    import anthropic

    client = anthropic.Anthropic(max_retries=10)
    t0 = time.time()
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": schema}},
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    meta = {"latency_s": round(time.time() - t0, 2), "input_tokens": resp.usage.input_tokens,
            "output_tokens": resp.usage.output_tokens, "stop_reason": resp.stop_reason}
    if resp.stop_reason == "refusal":
        return {"error": "refusal"}, meta
    text = "".join(b.text for b in resp.content if b.type == "text")
    try:
        return json.loads(text), meta
    except json.JSONDecodeError:
        return {"error": "unparseable", "raw": text[:500]}, meta


def run_prompt_only(rec: dict) -> tuple[dict, dict]:
    system = "You prepare post-exam paperwork for an optometry practice. A doctor reviews every draft.\n\n" + POLICY
    user = "Exam record (JSON):\n" + json.dumps(public_record(rec), indent=1)
    return _call(system, user, PROMPT_ONLY_SCHEMA)


def run_specd(rec: dict) -> tuple[dict, dict]:
    facts = {
        "lens_order_placed": rules.needs_lens_order(rec),
        "rx_expiry": rules.rx_expiry(rec),
        "default_recall_months": rules.default_recall_months(rec),
        "iop_high": rules.iop_flag(rec),
    }
    system = (
        "You prepare post-exam paperwork for an optometry practice. A doctor reviews every draft. Code has already copied the lens order, "
        "set the expiry dates and checked IOP; you do three things: (1) read the doctor's note for an unconditional return interval in "
        "months (null if none; a conditional 'return if not improving' is null), (2) list the doctor flags that come from the note text "
        "(RETINA_URGENT, DILATION_DECLINED, REFERRAL_ORDERED; IOP_HIGH is set by code, do not list it), (3) write the patient summary.\n\n"
        + POLICY
    )
    user = "Exam record (JSON):\n" + json.dumps(public_record(rec), indent=1) + "\n\nFacts computed by code:\n" + json.dumps(facts, indent=1)
    out, meta = _call(system, user, SPECD_SCHEMA)
    if "error" in out:
        return out, meta
    return assemble_specd(rec, out), meta


def assemble_specd(rec: dict, out: dict) -> dict:
    """Code owns every number and date; the model's text-derived fields are merged in."""
    rtc = out.get("doctor_return_months")
    months = rules.recall_months(rec, rtc)
    flags = [f for f in out.get("doctor_flags", []) if f["code"] != "IOP_HIGH"]
    if rules.iop_flag(rec):
        flags.append({"code": "IOP_HIGH", "reason": f"IOP {rec['iop']['od']}/{rec['iop']['os']} mmHg, limit {rules.IOP_LIMIT}"})
    return {
        "patient_summary": out["patient_summary"],
        "lens_order": rules.lens_order(rec),
        "rx_expiry": rules.rx_expiry(rec),
        "recall": {"interval_months": months,
                   "due_on": rules.add_months(date.fromisoformat(rec["exam_date"]), months).isoformat()},
        "doctor_flags": flags,
    }


SETUPS = {"prompt_only": run_prompt_only, "specd": run_specd}
