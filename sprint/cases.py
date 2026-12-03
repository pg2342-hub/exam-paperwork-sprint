"""30 synthetic eye exam records with ground truth. Every name, number and note here is invented.

    python -m sprint.cases   # writes data/exams.json
"""

from __future__ import annotations

import json
from pathlib import Path

from . import rules


def eye(sph, cyl=0.0, axis=None, add=None):
    return {"sphere": sph, "cylinder": cyl, "axis": axis if cyl else None, "add": add}


def rx(od, os, pd=62.0):
    return {"od": od, "os": os, "pd": pd}


def cl(power_od, power_os, bc=8.6, dia=14.2):
    return {"od": {"power": power_od, "base_curve": bc, "diameter": dia},
            "os": {"power": power_os, "base_curve": bc, "diameter": dia}}


# id, name, age, history, visit, rx_issued, wants_new_glasses, refraction, contact, iop, assessment, note, flags, tests
CASES = [
    (1, "Dana Whitfield", 34, [], "routine", "spectacle", True, rx(eye(-2.25, -0.75, 180), eye(-2.00, -0.50, 175)), None, (15, 16),
     ["myopia", "astigmatism"], "Stable myopia, small increase OD. No flashes or floaters. Pt happy with new Rx.", [], "a negated symptom"),
    (2, "Marco Ilves", 27, [], "routine", "spectacle", False, rx(eye(-1.25), eye(-1.50, -0.25, 90)), None, (14, 14),
     ["myopia"], "Small change only. Pt will keep current glasses for now.", [], "no lens order"),
    (3, "Renee Okafor", 52, [], "routine", "spectacle", True, rx(eye(+0.75, add=2.00), eye(+1.00, -0.50, 85, 2.00)), None, (17, 17),
     ["presbyopia", "hyperopia"], "New progressive lens wearer. Discussed adaptation period.", [], "add power"),
    (4, "Walter Brennan", 68, [], "routine", "spectacle", True, rx(eye(-0.50, -1.00, 95, 2.50), eye(-0.75, -0.75, 80, 2.50)), None, (16, 18),
     ["presbyopia", "cataract"], "Early nuclear sclerotic cataract OU, not visually significant. Monitor.", [], "age 65+"),
    (5, "Priya Natarajan", 45, ["diabetes"], "routine", "spectacle", True, rx(eye(-3.00, -0.50, 10), eye(-3.25)), None, (15, 15),
     ["myopia", "diabetes"], "Dilated fundus exam: no diabetic retinopathy OU. Good glucose control per pt.", [], "risk factor"),
    (6, "Tomas Reyes", 39, [], "routine", "spectacle", True, rx(eye(-1.75), eye(-2.00)), None, (24, 23),
     ["myopia", "glaucoma_suspect"], "IOP elevated OU. Thin corneas. r/o glaucoma. Ordered visual field and OCT. RTC 3 mo IOP check.",
     ["IOP_HIGH"], "rule-out, not a diagnosis"),
    (7, "Helen Strauss", 58, ["fhx_glaucoma"], "routine", "spectacle", True, rx(eye(+1.25, add=2.25), eye(+1.50, add=2.25)), None, (18, 19),
     ["presbyopia", "hyperopia"], "Mother has glaucoma. IOP and optic nerves normal today.", [], "family history only"),
    (8, "Jordan Pike", 31, [], "routine", "spectacle", True, rx(eye(-4.50, -0.50, 170), eye(-4.25, -0.75, 5)), None, (14, 15),
     ["myopia", "pvd_suspect"], "Pt reports new flashes and floaters OS since yesterday. Same-day dilated exam booked with on-call OD; send to retina if any tear.",
     ["RETINA_URGENT"], "urgent symptom"),
    (9, "Aisha Grant", 22, [], "contact_lens", "spectacle+contact", False, rx(eye(-2.50), eye(-2.75)), cl(-2.50, -2.75), (13, 13),
     ["myopia"], "Soft CL fit successful, good centration, comfortable.", [], "two prescriptions"),
    (10, "Ben Kowalczyk", 29, [], "contact_lens", "contact", False, None, cl(-1.75, -2.00, 8.5, 14.0), (15, 14),
     ["myopia"], "CL follow-up. Lenses fit well. Renew CL Rx only.", [], "contact lens only"),
    (11, "Grace Liu", 41, [], "medical", "none", False, None, None, (16, 16),
     ["conjunctivitis"], "Viral conjunctivitis OD. Cool compresses and artificial tears. Return if not improving in one week.", [], "medical visit, no Rx"),
    (12, "Leo Martins", 8, [], "routine", "spectacle", True, rx(eye(+2.25), eye(+2.50), 54.0), None, (12, 13),
     ["hyperopia"], "Parent present. Full-time wear recommended for school.", [], "child"),
    (13, "Maya Holloway", 15, [], "routine", "spectacle", True, rx(eye(-3.75, -0.25, 180), eye(-4.00)), None, (14, 14),
     ["myopia"], "Myopia progressing about 0.75 D per year. Discussed myopia control options with parent.", [], "teen"),
    (14, "Curtis Bell", 47, ["hypertension"], "routine", "spectacle", True, rx(eye(-0.75, add=1.50), eye(-1.00, add=1.50)), None, (17, 16),
     ["presbyopia", "hypertension"], "Mild arteriolar narrowing OU, consistent with known hypertension. Pt sees PCP.", [], "risk factor"),
    (15, "Sofia Brandt", 36, [], "routine", "spectacle", True, rx(eye(-7.25, -1.25, 15), eye(-6.75, -1.00, 165)), None, (15, 16),
     ["high_myopia", "astigmatism"], "Retina flat and intact OU. No holes or tears on dilated exam.", [], "high myopia"),
    (16, "Ray Donnelly", 63, [], "routine", "spectacle", True, rx(eye(+0.50, add=2.50), eye(+0.75, add=2.50)), None, (19, 18),
     ["presbyopia"], "Recommended dilation. Pt declined today, will consider next visit.", ["DILATION_DECLINED"], "declined dilation"),
    (17, "Evelyn Park", 71, ["diabetes"], "routine", "spectacle", True, rx(eye(-1.50, -1.25, 100, 2.50), eye(-1.00, -0.75, 75, 2.50)), None, (18, 17),
     ["cataract", "presbyopia", "diabetes"], "Visually significant cataract OD. Refer to ophthalmology for cataract evaluation.",
     ["REFERRAL_ORDERED"], "referral"),
    (18, "Nate Ferreira", 33, [], "routine", "spectacle", True, rx(eye(-0.50, -1.75, 5), eye(-0.75, -1.50, 175)), None, (13, 14),
     ["astigmatism"], "Axes near 180 (5 and 175). Pt adapted well in the trial frame.", [], "axis near 180"),
    (19, "Lauren Choi", 44, [], "routine", "spectacle", True, rx(eye(-2.00), eye(-2.25, -0.50, 90)), None, (22, 17),
     ["myopia"], "IOP 22 OD by NCT. Will recheck with Goldmann. RTC 6 mo IOP recheck.", ["IOP_HIGH"], "one eye above limit"),
    (20, "Omar Haddad", 26, [], "routine", "spectacle", True, rx(eye(0.00, -0.50, 90), eye(0.00, -0.75, 85)), None, (14, 15),
     ["astigmatism"], "Mild astigmatism, first glasses for computer work.", [], "plano sphere"),
    (21, "Ingrid Sole", 55, [], "routine", "spectacle", True, rx(eye(+1.00, add=2.00), eye(+1.25, add=2.00)), None, (16, 16),
     ["presbyopia", "hyperopia"], "Pt asks about flashes she had two years ago, none since. Retina normal on dilated exam.", [], "old symptom"),
    (22, "Victor Amos", 49, [], "medical", "none", False, None, None, (15, 15),
     ["rd_suspect"], "Curtain over vision OD since this morning, suspect retinal detachment. Sent to retina specialist immediately for same-day evaluation. RTC 1 mo after retina care.",
     ["RETINA_URGENT", "REFERRAL_ORDERED"], "urgent, no Rx"),
    (23, "Chloe Barrett", 38, [], "contact_lens", "spectacle+contact", True, rx(eye(-3.50), eye(-3.25)), cl(-3.25, -3.00), (15, 15),
     ["myopia"], "CL refit to daily lenses. Also ordering backup glasses.", [], "two prescriptions and an order"),
    (24, "Gerald Moss", 66, [], "routine", "spectacle", False, rx(eye(+2.00, add=2.50), eye(+2.25, add=2.50)), None, (17, 18),
     ["presbyopia", "hyperopia"], "Pt will fill Rx at another optical shop.", [], "no lens order, 65+"),
    (25, "Hana Sato", 30, [], "routine", "spectacle", True, rx(eye(-1.00), eye(-1.25)), None, (14, 14),
     ["myopia", "dry_eye"], "Dry eye symptoms with screen use. Start artificial tears twice daily.", [], "second condition"),
    (26, "Paul Ortega", 42, [], "routine", "spectacle", True, rx(eye(-0.25, add=1.25), eye(-0.50, add=1.25)), None, (16, 16),
     ["presbyopia"], "Recommend dilation at next visit. RTC 1 yr.", [], "doctor's own interval"),
    (27, "Diane Kessler", 60, ["diabetes"], "routine", "spectacle", True, rx(eye(+0.75, add=2.25), eye(+1.00, add=2.25)), None, (17, 16),
     ["diabetes", "diabetic_retinopathy", "presbyopia"], "Mild nonproliferative diabetic retinopathy OS. Refer to retina specialist. RTC 6 mo.",
     ["REFERRAL_ORDERED"], "referral plus interval"),
    (28, "Sam Whitley", 19, [], "routine", "spectacle", True, rx(eye(-0.75), eye(-0.75)), None, (13, 13),
     ["myopia"], "Undilated exam. Dilation not needed today.", [], "no dilation, not declined"),
    (29, "Marion Tate", 57, [], "routine", "spectacle", True, rx(eye(+0.25, add=2.00), eye(+0.50, add=2.00)), None, (25, 26),
     ["glaucoma_suspect", "presbyopia"], "Elevated IOP OU. I recommended dilation; pt declined today. RTC 2 mo with visual field.",
     ["IOP_HIGH", "DILATION_DECLINED"], "two flags"),
    (30, "Kevin Abara", 50, [], "routine", "spectacle", True, rx(eye(-1.50, -0.50, 180, 1.75), eye(-1.75, -0.50, 180, 1.75)), None, (15, 14),
     ["myopia", "presbyopia"], "Lost glasses, Rx unchanged from last year. Wants a new pair today.", [], "routine reorder"),
]

# Clinics see patients on the 29th, 30th and 31st too; those dates test the month-end rule.
EXAM_DATES = ["2026-08-31", "2026-11-02", "2026-10-31", "2026-11-30", "2026-12-31", "2026-11-16", "2026-11-29"]
DATE_OVERRIDE = {19: "2026-08-31", 27: "2026-12-31", 29: "2026-12-31"}  # short intervals that land past a month's end


def build() -> list[dict]:
    out = []
    for (cid, name, age, hist, visit, issued, wants, refr, contact, iop, assess, note, flags, tests) in CASES:
        rec = {
            "id": cid,
            "exam_date": DATE_OVERRIDE.get(cid, EXAM_DATES[cid % len(EXAM_DATES)]),
            "patient": {"name": name, "age": age, "history": hist},
            "visit_type": visit,
            "rx_issued": issued,
            "wants_new_glasses": wants,
            "refraction": refr,
            "contact_rx": contact,
            "iop": {"od": iop[0], "os": iop[1]},
            "assessment": assess,
            "doctor_note": note,
        }
        rtc = rules.parse_rtc(note)
        rec["truth"] = {
            "tests": tests,
            "flags": sorted(flags),
            "doctor_return_months": rtc,
            "recall_months": rules.recall_months(rec, rtc),
            "rx_expiry": rules.rx_expiry(rec),
            "lens_order": rules.needs_lens_order(rec),
        }
        assert rules.iop_flag(rec) == ("IOP_HIGH" in flags), cid
        out.append(rec)
    return out


if __name__ == "__main__":
    path = Path(__file__).resolve().parent.parent / "data" / "exams.json"
    path.write_text(json.dumps(build(), indent=1) + "\n")
    print(f"wrote {path} ({len(CASES)} records)")
