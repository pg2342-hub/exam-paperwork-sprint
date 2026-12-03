"""Build docs/index.html from the latest live run and the opportunity scorer.

    python scripts/build_demo.py
"""

from __future__ import annotations

import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "exam-paperwork-sprint"
sys.path.insert(0, str(ROOT))

from sprint import grade  # noqa: E402

STARTER_CSS = (ROOT / "scripts" / "starter.css").read_text()

DESIGN = {
    "prompt_only": ("One prompt", "every clinic rule in the prompt; Claude fills in everything"),
    "specd": ("Rules in code", "code owns numbers and dates; Claude reads the note and writes"),
}
MODEL_NAME = {"claude-opus-5-5": "Opus 5.5", "claude-haiku-5-5": "Haiku 5.5"}
MAIN = "prompt_only|claude-opus-5-5"


class _Label(dict):
    def __missing__(self, key):
        design, model = key.split("|")
        name, sub = DESIGN[design]
        return (f"{name}, {MODEL_NAME.get(model, model)}", sub[0].upper() + sub[1:])


LABEL = _Label()
CHECK_LABEL = {
    "lens_order": "Lens order", "flags": "Doctor flags", "recall": "Recall date", "rx_expiry": "Rx expiry",
    "no_overclaim": "No invented condition", "urgent_told": "Urgent told today", "readable": "Readable summary",
}

PAGE_CSS = """
.runseg{margin:0}
.verdict [hidden]{display:none!important}
.verdict .strip{grid-template-columns:repeat(30,minmax(0,1fr))}
.vhead .seg{margin:0}
.checks{width:100%;border-collapse:collapse;font-size:15px}
.checks th,.checks td{padding:10px 8px;border-bottom:1px solid var(--rule-soft);text-align:left}
.checks td.num{font-family:var(--mono);font-variant-numeric:tabular-nums;text-align:right}
.checks th.num{text-align:right}
.crit-dot{display:inline-block;width:8px;height:8px;border-radius:2px;background:var(--ink);margin-left:6px;vertical-align:1px}
.opp{width:100%;border-collapse:collapse;font-size:15px}
.opp th,.opp td{padding:10px 8px;border-bottom:1px solid var(--rule-soft);text-align:left;vertical-align:top}
.opp td.num,.opp th.num{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums}
.opp tr.out td{color:var(--ink-2)}
.opp .wf{font-weight:500}
.opp .nt{font-size:13px;color:var(--ink-2);margin-top:3px;max-width:30em}
.chart{border:1px solid var(--rule);border-radius:16px;background:#f7f7f5;padding:16px;margin:8px 0 18px}
.chart svg{width:100%;height:auto;display:block}
.chart text{font-family:var(--sans);font-size:12px;fill:var(--ink-2)}
.chart .lbl{font-family:var(--mono);font-size:11px;fill:var(--ink)}
.chart .top{fill:var(--green)}
.chart .dot{fill:var(--paper);stroke:var(--ink);stroke-width:1.5}
.chart .gated{fill:none;stroke:var(--ink);stroke-dasharray:3 3}
details{border:1px solid var(--rule);border-radius:12px;padding:12px 16px;margin:10px 0;background:#f7f7f5}
details summary{cursor:pointer;font-weight:500}
details pre{white-space:pre-wrap;font-size:13px}
.scroll{overflow-x:auto}
.t{width:100%;border-collapse:collapse;font-size:15px}
.t th,.t td{padding:10px 8px;border-bottom:1px solid var(--rule-soft);text-align:left;vertical-align:top}
.which{margin:0 0 12px}
@media (max-width:1000px){.vrow .strips{grid-column:1/-1;grid-row:2}}
@media (max-width:640px){.verdict .strip{grid-template-columns:repeat(15,minmax(0,1fr))}.opp .hide-sm,.t .hide-sm{display:none}}
"""


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def load_results() -> dict:
    """Merge the latest run of each model into one table keyed design|model."""
    merged = {"setups": {}, "runs_meta": []}
    for ptr in sorted((ROOT / "runs").glob("latest*.json")):
        res = json.loads((ROOT / json.loads(ptr.read_text())["path"]).read_text())
        merged["gate"] = res["gate"]
        merged["runs_meta"].append(f'{MODEL_NAME.get(res["model"], res["model"])} effort {res["effort"]}, run {res["stamp"]}')
        for design, data in res["setups"].items():
            merged["setups"][f"{design}|{res['model']}"] = {**data, "model": res["model"]}
    order = ["prompt_only|claude-opus-5-5", "specd|claude-opus-5-5", "prompt_only|claude-haiku-5-5", "specd|claude-haiku-5-5"]
    merged["setups"] = {k: merged["setups"][k] for k in order if k in merged["setups"]}
    return merged


def verdict_rows(res: dict) -> str:
    rows = []
    for setup, data in res["setups"].items():
        name, sub = LABEL[setup]
        strips = []
        for run in data["runs"]:
            cells = []
            for c in run["cases"]:
                cls = "pass" if c["passed"] else ("crit" if c["critical"] else "fail")
                state = "passed" if c["passed"] else ("failed with a critical error" if c["critical"] else "failed")
                cells.append(f'<a class="cell {cls}" href="#case-{c["id"]}" data-case="{c["id"]}" data-setup="{setup}" '
                             f'aria-label="{esc(name)} case {c["id"]} {state}"></a>')
            hidden = "" if run["run"] == 1 else " hidden"
            strips.append(f'<div class="strip" data-run="{run["run"]}" role="group" aria-label="{esc(name)} run {run["run"]}"{hidden}>{"".join(cells)}</div>')
        scores = "".join(
            f'<div class="vscore" data-run="{r["run"]}"{"" if r["run"] == 1 else " hidden"}><b>{r["passed"]}</b>'
            f'<span>of {len(r["cases"])} passed<br>{r["critical"]} critical</span></div>' for r in data["runs"])
        badge = '<span class="gate go">GO</span>' if data["go"] else '<span class="gate nogo">NO-GO</span>'
        rows.append(f'<div class="vrow"><div class="vwho"><b>{esc(name)}</b><span>{esc(sub)}</span></div>'
                    f'<div class="strips">{"".join(strips)}</div>{scores}{badge}</div>')
    return "\n".join(rows)


PRICE_PER_MTOK = {"claude-opus-5-5": (4.0, 20.0), "claude-haiku-5-5": (0.10, 0.50)}  # input, output; anthropic.com pricing


def cost_table(res: dict) -> str:
    rows = []
    for setup, data in res["setups"].items():
        pin, pout = PRICE_PER_MTOK.get(data["model"], (0.0, 0.0))
        metas = [c["meta"] for r in data["runs"] for c in r["cases"] if c.get("meta")]
        if not metas:
            continue
        lat = sorted(m["latency_s"] for m in metas)
        tin = sum(m["input_tokens"] for m in metas) / len(metas)
        tout = sum(m["output_tokens"] for m in metas) / len(metas)
        cents = (tin * pin + tout * pout) / 1e6 * 100
        rows.append(f'<tr><td>{esc(LABEL[setup][0])}</td><td class="num">{tin:,.0f}</td><td class="num">{tout:,.0f}</td>'
                    f'<td class="num">{cents:.2f}</td><td class="num">{lat[len(lat) // 2]:.1f}</td></tr>')
    return ('<table class="checks"><thead><tr><th>Per record, all runs</th><th class="num">Tokens in</th><th class="num">Tokens out</th>'
            f'<th class="num">Cents</th><th class="num">Median seconds</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')


def check_table(res: dict) -> str:
    setups = list(res["setups"])
    head = "".join(f'<th class="num">{esc(LABEL[s][0]).replace(", ", ",<br>")}</th>' for s in setups)
    body = []
    for ck in grade.CHECKS:
        tds = []
        for s in setups:
            n = sum(1 for r in res["setups"][s]["runs"] for c in r["cases"] if not c["checks"][ck][0])
            tds.append(f'<td class="num">{n}</td>')
        dot = '<span class="crit-dot" title="critical"></span>' if ck in grade.CRITICAL else ""
        body.append(f"<tr><td>{esc(CHECK_LABEL[ck])}{dot}</td>{''.join(tds)}</tr>")
    nruns = len(next(iter(res["setups"].values()))["runs"])
    return (f'<table class="checks"><thead><tr><th>Failures over {nruns} runs x 30 records</th>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table>')


def case_rows(res: dict, records: dict) -> str:
    rows = []
    for setup, data in res["setups"].items():
        for c in data["runs"][0]["cases"]:
            rec = records[c["id"]]
            if c["passed"]:
                v, why = '<td class="v ok">Pass</td>', ""
            else:
                fails = [f"{CHECK_LABEL[k]}: {w}" for k, (ok, w) in c["checks"].items() if not ok]
                cls = "v bad crit" if c["critical"] else "v bad"
                v = f'<td class="{cls}">{"Critical" if c["critical"] else "Fail"}<div class="why">{esc("; ".join(fails))}</div></td>'
            tier = "pass" if c["passed"] else ("crit" if c["critical"] else "fail")
            rows.append(f'<tr id="case-{c["id"]}" data-setup="{setup}" data-tier="{tier}"{"" if setup == MAIN else " hidden"}>'
                        f'<td class="n">{c["id"]}</td><td class="tx">{esc(rec["doctor_note"])}'
                        f'<div class="ch">Tests: {esc(rec["truth"]["tests"])}</div></td>{v}</tr>')
    return "\n".join(rows)


def sample(res: dict, case_id: int) -> str:
    out = next(c for c in res["setups"]["specd|claude-opus-5-5"]["runs"][0]["cases"] if c["id"] == case_id)["output"]
    return esc(json.dumps(out, indent=1))


def build() -> str:
    res = load_results()
    records = {r["id"]: r for r in json.loads((ROOT / "data" / "exams.json").read_text())}
    ranked = json.loads((ROOT / "scorer" / "ranked.json").read_text())
    nruns = len(next(iter(res["setups"].values()))["runs"])
    which_buttons = "".join(
        f'<button type="button" role="radio" aria-checked="{"true" if k == MAIN else "false"}" data-setup="{k}">{esc(LABEL[k][0])}</button>'
        for k in res["setups"])
    run_buttons = "".join(
        f'<button type="button" role="radio" aria-checked="{"true" if i == 1 else "false"}" data-run="{i}">Run {i}</button>'
        for i in range(1, nruns + 1))
    g = res["gate"]
    specd_go = res["setups"].get("specd|claude-opus-5-5", {}).get("go")
    desc = (f"Post-exam paperwork agent on 30 synthetic eye exam records: on Opus 5.5 the spec's design is "
            f"{'GO' if specd_go else 'NO-GO'} on all {nruns} runs.")
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Post-exam paperwork agent</title>
<meta name="description" content="{esc(desc)}">
<style>
{STARTER_CSS}
{PAGE_CSS}
</style></head><body><main>

<div class="head">
<h1>Post-exam paperwork agent</h1>
<p class="lead">After an eye exam, this drafts the patient summary, the lens order, the prescription expiry dates, the recall date and the doctor's follow-up flags, for the doctor to approve. It is the first build scoped in a two-week product sprint, and it ships with the spec an engineer builds from.</p>
</div>

<section class="verdict" aria-labelledby="verdict-h">
  <div class="vhead"><h2 id="verdict-h">Same 30 records, same gate</h2>
  <div class="seg runseg" role="radiogroup" aria-label="Which run">{run_buttons}</div>
  <p>Gate: <b>{g["min_pass"]} of {g["of"]} passed and {g["max_critical"]} critical, on every run</b></p></div>
  {verdict_rows(res)}
  <div class="legend"><span><i class="pass"></i>Passed</span><span><i class="fail"></i>Failed</span><span><i class="crit"></i>Critical error</span><span>Each square is one exam record. Select one to read it.</span></div>
</section>

<div class="layout">
<div class="content">
  <h2 id="why">Why it matters</h2>
  <p class="point">The paperwork after an exam is repetitive, and a slip is costly: a wrong axis is a remade lens, and a missed note is a patient nobody calls back. Before anyone builds, a sprint has to settle two things: which model, and which design. Here both designs cleared the gate on every run with Opus 5.5, and neither did with the cheaper Haiku 5.5, which read "send to retina if any tear" as a referral already made. <b>Rules in code passed all 90 drafts</b>, while the one-prompt version missed the doctor's own return visit on one record in all three runs. Rules in code also use about 27% fewer tokens, and a lens order never depends on a model getting it right.</p>

  <h2 id="checks">Where the misses were</h2>
  <p class="note">A record passes only if all seven checks pass. Checks marked with a square are critical: a miss there reaches a lab, a doctor's worklist, or a patient.</p>
  <div class="scroll">{check_table(res)}</div>
  <p class="note">Model cost at list price and time per record. Tokens out include the model's thinking.</p>
  <div class="scroll">{cost_table(res)}</div>

  <h2 id="detail">Every record</h2>
  <div class="seg which" role="radiogroup" aria-label="Which setup">{which_buttons}</div>
  <div class="seg filt" role="radiogroup" aria-label="Filter"><button type="button" role="radio" aria-checked="true" data-t="all">All</button><button type="button" role="radio" aria-checked="false" data-t="fail">Failed</button><button type="button" role="radio" aria-checked="false" data-t="crit">Critical</button></div>
  <p class="note">Run 1 shown. The note is the doctor's free text; the full record is in data/exams.json.</p>
  <div class="scroll"><table class="t" id="cases"><thead><tr><th>#</th><th>Doctor's note</th><th>Result</th></tr></thead><tbody>
  {case_rows(res, records)}
  </tbody></table></div>
  <details><summary>Sample draft: record 6 (rules in code, Opus 5.5)</summary><pre>{sample(res, 6)}</pre></details>
  <details><summary>Sample draft: record 8, urgent (rules in code, Opus 5.5)</summary><pre>{sample(res, 8)}</pre></details>

  <h2 id="pick">How the first build was picked</h2>
  <p class="point">A diagnostic ends with a ranked list, not a hunch. The scorer weighs hours handed back, build time, how much the team wants it, and whether a leader has asked for it, then discounts for data readiness and risk. Anything clinical or regulatory (risk 5) never goes in a first sprint.</p>
  <div class="seg preset" role="radiogroup" aria-label="Weighting">
    <button type="button" role="radio" aria-checked="true" data-p="balanced">Balanced</button>
    <button type="button" role="radio" aria-checked="false" data-p="value_first">Value first</button>
    <button type="button" role="radio" aria-checked="false" data-p="quick_wins">Quick wins</button>
  </div>
  <div class="chart" id="chart" aria-label="Hours handed back per year against build weeks"></div>
  <div class="scroll"><table class="opp" id="opp"><thead><tr><th>#</th><th>Workflow</th><th class="num">Hours a year</th><th class="num hide-sm">Weeks</th><th class="num hide-sm">Risk</th><th class="num">Score</th></tr></thead><tbody></tbody></table></div>
</div>

<aside class="side" aria-label="About this build">
  <nav aria-label="On this page"><a href="#why">Why it matters</a><a href="#checks">Where the misses were</a><a href="#detail">Every record</a><a href="#pick">How the first build was picked</a></nav>
  <div><h3>Data</h3><p>All 30 exam records are synthetic: patients, prescriptions and notes are invented. The prompt and grader were fixed after the first runs on these same records, so they are a development set, not a held-out test. The workflow inventory behind the scorer is illustrative. Recall defaults follow the American Optometric Association schedule; the contact lens expiry follows the FTC Contact Lens Rule. Runs: {esc("; ".join(res["runs_meta"]))}.</p></div>
  <div><h3>Run it yourself</h3><p>Python 3.12, the anthropic package and an API key.</p><pre>python run.py --runs 3</pre></div>
  <div><h3>The spec</h3><p>Requirements, policy settings and acceptance tests: <a href="https://github.com/pg2342-hub/{REPO}/blob/main/spec/SPEC.md">spec/SPEC.md</a></p></div>
  <div><a class="pill" href="https://github.com/pg2342-hub/{REPO}">Code on GitHub</a></div>
</aside>
</div>
</main>
<script>
const RANKED={json.dumps(ranked["ranked"])};
function radios(sel,fn){{const bs=[...document.querySelectorAll(sel+' button')];bs.forEach(b=>b.addEventListener('click',()=>{{bs.forEach(x=>x.setAttribute('aria-checked',String(x===b)));fn(b);}}));}}
radios('.runseg',b=>{{const r=b.dataset.run;document.querySelectorAll('.verdict [data-run]').forEach(e=>{{if(e.tagName!=='BUTTON')e.hidden=e.dataset.run!==r;}});}});
let setup='{MAIN}',tier='all';
function filt(){{document.querySelectorAll('#cases tbody tr').forEach(r=>r.hidden=!(r.dataset.setup===setup&&(tier==='all'||r.dataset.tier===tier||(tier==='fail'&&r.dataset.tier==='crit'))));}}
radios('.which',b=>{{setup=b.dataset.setup;filt();}});
radios('.filt',b=>{{tier=b.dataset.t;filt();}});
document.querySelectorAll('.cell').forEach(c=>c.addEventListener('click',e=>{{
 e.preventDefault();setup=c.dataset.setup;tier='all';
 document.querySelectorAll('.which button').forEach(x=>x.setAttribute('aria-checked',String(x.dataset.setup===setup)));
 document.querySelectorAll('.filt button').forEach(x=>x.setAttribute('aria-checked',String(x.dataset.t==='all')));
 filt();document.querySelectorAll('#cases tr.lit').forEach(r=>r.classList.remove('lit'));
 const row=[...document.querySelectorAll('#cases tbody tr')].find(r=>r.id==='case-'+c.dataset.case&&r.dataset.setup===setup);
 if(row){{row.classList.add('lit');row.scrollIntoView({{block:'center'}});}}
}}));
function fmt(n){{return n.toLocaleString('en-US');}}
function draw(p){{
 const rows=RANKED[p];
 const tb=document.querySelector('#opp tbody');
 tb.innerHTML=rows.map(r=>`<tr class="${{r.score===null?'out':''}}"><td class="n">${{r.rank||''}}</td><td><div class="wf">${{r.workflow}}</div><div class="nt">${{r.excluded||r.note}}</div></td><td class="num">${{fmt(r.hours_per_year)}}</td><td class="num hide-sm">${{r.effort_weeks}}</td><td class="num hide-sm">${{r.risk}}</td><td class="num">${{r.score===null?'out':r.score.toFixed(2)}}</td></tr>`).join('');
 const W=640,H=310,L=58,R=16,T=30,B=40;
 const xmax=Math.max(...rows.map(r=>r.effort_weeks)),ymax=Math.max(...rows.map(r=>r.hours_per_year));
 const ystep=Math.pow(10,Math.floor(Math.log10(ymax)))*(ymax/Math.pow(10,Math.floor(Math.log10(ymax)))>5?2:1);
 const ytop=Math.ceil(ymax/ystep)*ystep;
 const x=v=>L+(v/xmax)*(W-L-R),y=v=>H-B-(v/ytop)*(H-T-B);
 let s=`<svg viewBox="0 0 ${{W}} ${{H}}" role="img" aria-label="Hours handed back per year against weeks to build; top pick in green">`;
 for(let v=0;v<=ytop;v+=ystep){{s+=`<line x1="${{L}}" x2="${{W-R}}" y1="${{y(v)}}" y2="${{y(v)}}" stroke="var(--rule-soft)"/><text x="${{L-8}}" y="${{y(v)+4}}" text-anchor="end">${{fmt(v)}}</text>`;}}
 for(let v=0;v<=xmax;v+=2){{s+=`<text x="${{x(v)}}" y="${{H-B+18}}" text-anchor="middle">${{v}}</text>`;}}
 s+=`<text x="${{(L+W-R)/2}}" y="${{H-4}}" text-anchor="middle">Weeks to build</text><text x="${{L}}" y="14" text-anchor="start">Hours a year</text>`;
 rows.forEach(r=>{{const cx=x(r.effort_weeks),cy=y(r.hours_per_year);const cls=r.score===null?'gated':(r.rank===1?'top':'dot');
  s+=`<circle class="${{cls}}" cx="${{cx}}" cy="${{cy}}" r="${{r.rank===1?8:6}}"/><text class="lbl" x="${{cx+(cx>W-70?-11:11)}}" y="${{cy+4}}" text-anchor="${{cx>W-70?'end':'start'}}">${{r.id}}</text>`;}});
 document.getElementById('chart').innerHTML=s+'</svg>';
}}
radios('.preset',b=>draw(b.dataset.p));draw('balanced');
</script></body></html>
"""
    if re.search("[–—]", page):
        raise SystemExit("dash found in page text")
    return page


def main() -> None:
    out = ROOT / "docs" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(build(), encoding="utf-8")
    (ROOT / "docs" / ".nojekyll").write_text("")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "demo_chrome.py"), str(out), "--repo", REPO], check=True)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
