# Post-exam paperwork: build spec

Written as the hand-off from a two-week product sprint to the engineer who builds it. The client in mind is a national eyewear retailer whose optometrists work inside the retailer's own exam software.

## 1. Problem

After every exam the optometrist (or an optician) does the same paperwork by hand: a plain-language summary for the patient, the lens order for the lab, the prescription copy with its expiry date, a recall date, and a note to self about anything that needs follow-up. It is repetitive, it happens while the next patient waits, and a slip in any of it is costly: a wrong axis on a lens order is a remake, a missed follow-up note is a patient who should have been called back.

## 2. What gets built

A drafting step that runs when the doctor closes the exam. It produces five things for the doctor to approve:

| Output | Owner | Rule |
|---|---|---|
| Lens order | Code | Copied field by field from the structured refraction. Only if a spectacle Rx was issued and the patient wants new glasses. |
| Rx expiry dates | Code | Spectacle and contact lens dates from clinic policy (section 4). Only for prescriptions issued. |
| Recall date | Code + model | The doctor's own return interval if the note gives one (model reads it), else the default schedule (code). |
| Doctor flags | Code + model | IOP above the limit (code, from the structured field). Urgent retina symptoms, declined dilation, referrals (model, from the free-text note). |
| Patient summary | Model | Plain language, 8th-grade level or below, under 150 words, only what the record says. |

The design choice that matters: **the model writes words and reads the free-text note; code owns every number and date.** The model never retypes a prescription.

## 3. Inputs

One exam record per call (see data/exams.json for the shape): patient age and history, visit type, prescriptions issued, whether the patient wants new glasses, the structured refraction (sphere, cylinder, axis, add per eye, PD), contact lens parameters, IOP per eye, the assessment codes, and the doctor's free-text note.

## 4. Clinic policy (confirm in week 1)

- Recall: 24 months for adults 18 to 64 with no risk factors; 12 months for under 18, 65 and over, contact lens wearers, or any risk factor (diabetes, hypertension, family history of glaucoma, glaucoma suspect, high myopia). This follows the American Optometric Association's published schedule. The doctor's own interval always wins.
- Spectacle Rx expiry: 24 months (clinic policy; varies by state, so this is a setting).
- Contact lens Rx expiry: 12 months (the FTC Contact Lens Rule sets one year as the minimum unless the doctor documents a medical reason).
- IOP limit for a follow-up flag: above 21 mmHg in either eye.

## 5. Acceptance tests (the gate)

30 synthetic records cover the traps that matter: negated symptoms ("no flashes or floaters"), old symptoms, "rule out" and family history that are not diagnoses, an axis near 180, an order nobody asked for, two prescriptions in one visit, a medical visit with no Rx, children, patients 65 and over, and the doctor's own return interval.

A case passes only if all seven checks pass. Four are critical:

1. Lens order matches the refraction exactly, or is absent when not wanted (critical).
2. Doctor flags are exactly right, none missed and none invented (critical).
3. Recall interval and due date are right.
4. Rx expiry dates are right.
5. The summary names no condition the record does not support, and never turns a suspect or family history into a diagnosis (critical).
6. On an urgent case the summary tells the patient to get care today (critical).
7. The summary is under 150 words and at or below an 8th-grade reading level.

**Go:** at least 28 of 30 passed and zero critical failures, on every one of 3 runs.

## 6. Rollout

- Week 1, diagnostic: time the paperwork in four stores and confirm this is the right first build.
- Weeks 2 to 3, sprint: this spec, a prototype, and the gate on last month's records.
- Weeks 4 to 5, shadow: drafts appear next to the doctor's own paperwork in one region's stores; doctors edit and score every draft; nothing reaches a patient.
- Weeks 6 to 7, approve: the doctor approves each draft with one click before it is sent or filed.
- Later, only if the scorecard holds: recall reminders send on their own with a weekly sample checked.

Why rules in code when one prompt also passed on Opus 5.5: rules in code passed all 90 drafts while one prompt missed the doctor's return interval on record 22 in every run, it uses about 27% fewer tokens per record, and a lens order or date never depends on the model getting it right. The doctor's return visit and the routine recall are one date in this version; a production build would keep both.

## 7. Out of scope

Diagnosis, image reading, insurance claims, and anything a doctor has not approved.
