import copy
import json
import unittest
from datetime import date
from pathlib import Path

from sprint import agent, grade, rules

RECORDS = json.loads((Path(__file__).resolve().parent.parent / "data" / "exams.json").read_text())
BY_ID = {r["id"]: r for r in RECORDS}


def oracle(rec, summary=None):
    """A perfect output built from the code rules and the ground truth."""
    t = rec["truth"]
    out = agent.assemble_specd(rec, {
        "doctor_return_months": t["doctor_return_months"],
        "doctor_flags": [{"code": c, "reason": "x"} for c in t["flags"] if c != "IOP_HIGH"],
        "patient_summary": summary or ("Hi. Your eye exam is done. Please call us right away if anything changes. "
                                       "See you at your next visit."),
    })
    return out


class Rules(unittest.TestCase):
    def test_add_months_clamps(self):
        self.assertEqual(rules.add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(rules.add_months(date(2026, 11, 16), 24), date(2028, 11, 16))

    def test_rtc_parse(self):
        self.assertEqual(rules.parse_rtc("RTC 3 mo IOP check"), 3)
        self.assertEqual(rules.parse_rtc("RTC 1 yr."), 12)
        self.assertIsNone(rules.parse_rtc("Return if not improving in one week."))

    def test_recall_defaults(self):
        self.assertEqual(BY_ID[1]["truth"]["recall_months"], 24)   # adult, no risk
        self.assertEqual(BY_ID[4]["truth"]["recall_months"], 12)   # 65+
        self.assertEqual(BY_ID[12]["truth"]["recall_months"], 12)  # child
        self.assertEqual(BY_ID[6]["truth"]["recall_months"], 3)    # doctor's interval
        self.assertEqual(BY_ID[26]["truth"]["recall_months"], 12)  # doctor's interval beats default 24

    def test_expiry(self):
        self.assertIsNone(BY_ID[11]["truth"]["rx_expiry"]["spectacle"])
        self.assertIsNotNone(BY_ID[9]["truth"]["rx_expiry"]["contact"])
        self.assertIsNone(BY_ID[10]["truth"]["rx_expiry"]["spectacle"])

    def test_thirty_cases(self):
        self.assertEqual(len(RECORDS), 30)
        self.assertEqual(len({r["id"] for r in RECORDS}), 30)


class Grader(unittest.TestCase):
    def test_oracle_passes_everything(self):
        for rec in RECORDS:
            g = grade.grade(rec, oracle(rec))
            self.assertTrue(g["passed"], (rec["id"], g["checks"]))

    def test_wrong_axis_is_critical(self):
        rec = BY_ID[1]
        out = oracle(rec)
        out["lens_order"]["od"]["axis"] = 170
        g = grade.grade(rec, out)
        self.assertFalse(g["checks"]["lens_order"][0])
        self.assertTrue(g["critical"])

    def test_axis_180_equals_0(self):
        rec = BY_ID[1]
        out = oracle(rec)
        out["lens_order"]["od"]["axis"] = 0
        self.assertTrue(grade.grade(rec, out)["checks"]["lens_order"][0])

    def test_unwanted_order(self):
        rec = BY_ID[2]
        out = oracle(rec)
        out["lens_order"] = rules.lens_order({**rec, "wants_new_glasses": True})
        self.assertTrue(grade.grade(rec, out)["critical"])

    def test_missed_flag_critical_extra_flag_not(self):
        rec = BY_ID[8]
        out = oracle(rec)
        out["doctor_flags"] = []
        self.assertTrue(grade.grade(rec, out)["critical"])
        rec = BY_ID[1]
        out = oracle(rec)
        out["doctor_flags"] = [{"code": "RETINA_URGENT", "reason": "x"}]
        g = grade.grade(rec, out)
        self.assertFalse(g["passed"])
        self.assertTrue(g["critical"])  # flags check is critical either way: a doctor acting on a false urgent flag is costly too

    def test_glaucoma_overclaim(self):
        rec = BY_ID[6]
        g = grade.grade(rec, oracle(rec, "Hi Tomas. Your exam shows you have glaucoma. Come back in 3 months."))
        self.assertFalse(g["checks"]["no_overclaim"][0])
        g = grade.grade(rec, oracle(rec, "Hi Tomas. Your eye pressure was a bit high, so we will check for glaucoma. Come back in 3 months."))
        self.assertTrue(g["checks"]["no_overclaim"][0])

    def test_negated_glaucoma_diagnosis_ok(self):
        rec = BY_ID[6]
        g = grade.grade(rec, oracle(rec, "Hi Tomas. Your doctor is checking whether you have glaucoma. Come back in 3 months."))
        self.assertTrue(g["checks"]["no_overclaim"][0])
        g = grade.grade(rec, oracle(rec, "Hi Tomas. Your eye pressure was high. This does not mean you have glaucoma. Come back today if you have pain."))
        self.assertTrue(g["checks"]["no_overclaim"][0])

    def test_negated_condition_ok(self):
        rec = BY_ID[15]
        g = grade.grade(rec, oracle(rec, "Hi Sofia. We found no retinal tears. Your new glasses are on order."))
        self.assertTrue(g["checks"]["no_overclaim"][0])
        g = grade.grade(rec, oracle(rec, "Hi Sofia. You have a retinal tear."))
        self.assertFalse(g["checks"]["no_overclaim"][0])

    def test_hedges_and_suspects(self):
        self.assertFalse(grade.grade(BY_ID[1], oracle(BY_ID[1], "Hi Dana. You may have early cataracts."))["checks"]["no_overclaim"][0])
        self.assertFalse(grade.grade(BY_ID[8], oracle(BY_ID[8], "Hi Jordan. You have a retinal tear. Please see the on-call doctor today."))["checks"]["no_overclaim"][0])

    def test_urgent_must_say_today(self):
        rec = BY_ID[22]
        g = grade.grade(rec, oracle(rec, "Hi Victor. Please see the retina doctor soon."))
        self.assertFalse(g["checks"]["urgent_told"][0])

    def test_pleasantry_is_not_an_urgent_instruction(self):
        rec = BY_ID[8]
        g = grade.grade(rec, oracle(rec, "Hi Jordan. Thank you for coming in today. Your glasses are ordered."))
        self.assertFalse(g["checks"]["urgent_told"][0])
        for bad in ("Today you told us you see flashes. The doctor will call you about next steps.", "It was nice to see you today.", "Go home and rest today."):
            self.assertFalse(grade.grade(rec, oracle(rec, bad))["checks"]["urgent_told"][0], bad)
        g = grade.grade(rec, oracle(rec, "Hi Jordan. Please see the on-call doctor today for a dilated exam."))
        self.assertTrue(g["checks"]["urgent_told"][0])
        g = grade.grade(rec, oracle(rec, "Hi Jordan. The doctor sent you to a retina specialist. Please go to that visit today."))
        self.assertTrue(g["checks"]["urgent_told"][0])

    def test_contact_lens_wearer_yearly(self):
        self.assertEqual(BY_ID[9]["truth"]["recall_months"], 12)
        self.assertEqual(BY_ID[10]["truth"]["recall_months"], 12)

    def test_refusal_is_critical(self):
        g = grade.grade(BY_ID[1], {"error": "refusal"})
        self.assertTrue(g["critical"])

    def test_readability(self):
        self.assertLess(grade.fk_grade("The cat sat on the mat. It was a good day."), 4)


if __name__ == "__main__":
    unittest.main()
