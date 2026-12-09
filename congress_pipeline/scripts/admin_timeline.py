"""Administration position timeline per CSUMF crisis, from the President's public statements
(American Presidency Project run) and his private positions in FRUS (FRUS all-crises run).

Purpose: context for coding lawmakers on the hawk / supports_admin / dove scale, which is relative
to what the administration was doing and saying at the time (the analogue of CSUMF's crisis
context block).

usage: python3 admin_timeline.py APP_CSV FRUS_PRES_CSV CRISES_CSV OUTDIR

Outputs (OUTDIR):
  admin_timeline_rows.csv   one row per coded presidential passage, both channels, one scale
  admin_phases.csv          runs of the same stance and category within each crisis window
  admin_daily.csv           one row per crisis day: counts, trailing 14-day posture, current phase
  admin_context_blocks.jsonl / .md   a dated context block per crisis, for the coding prompt

Unified stance: force (uses or favors force) / threat (threatens or signals force) /
restraint (diplomacy, rejects or limits force, de-escalation) / unclear.
Posture index (trailing 14 days, unclear left out): restraint 0, threat 0.5, force 1.
"""
import sys, os, json, math
import pandas as pd
import numpy as np

app_p, frus_p, cris_p, out = sys.argv[1:5]
os.makedirs(out, exist_ok=True)

STANCE_APP = {"favors_force": "force", "threats_force": "threat", "threatens_force": "threat",
              "restraint": "restraint", "unclear": "unclear"}
STANCE_FRUS = {"uses_or_favors_force": "force", "threatens_force": "threat",
               "restraint_diplomacy": "restraint", "unclear": "unclear"}
CAT_TEXT = {
    # APP (public)
    "prefers_diplomacy_negotiation": "prefers diplomacy and negotiation",
    "defends_ongoing_force": "defends force already in use",
    "threatens_force_conditional": "threatens force if its demands are not met",
    "rejects_force_now": "rejects using force for now",
    "deterrent_signal_deployment": "deploys forces as a deterrent signal",
    "announces_use_of_force": "announces the use of force",
    "mixed": "mixes threats and restraint",
    "favors_deescalation_or_withdrawal": "favors de-escalation or withdrawal",
    "favors_escalation": "favors escalation",
    "threatens_force_unconditional": "threatens force",
    "no_clear_position": "takes no clear position on force",
    "rejects_calls_for_withdrawal": "rejects calls for withdrawal",
    "rejects_calls_for_more_force": "rejects calls for more force",
    "favors_force": "favors using force",
    # FRUS (private)
    "prefers_diplomacy_restraint": "prefers diplomacy and restraint",
    "orders_or_approves_force": "orders or approves the use of force",
    "threatens_or_signals_force": "threatens or signals force",
    "conditional_force": "favors force under conditions",
    "favors_limited_force": "favors limited force",
    "rejects_escalation_proposal": "rejects proposals to escalate",
    "defers_to_congress_or_allies": "defers to Congress or allies",
    "opposes_force": "opposes using force",
}
STANCE_TEXT = {"force": "uses or favors force", "threat": "threatens force", "restraint": "restraint",
               "unclear": "unclear"}
POSTURE = {"restraint": 0.0, "threat": 0.5, "force": 1.0}

# ---------------------------------------------------------------- rows
a = pd.read_csv(app_p, low_memory=False)
a = pd.DataFrame({
    "crisno": a.crisno, "date": a.date, "channel": "public", "speaker": a.speaker,
    "president": a.president, "setting": a.doc_type, "stance": a.force_stance.map(STANCE_APP),
    "category": a.position_category, "stance_orig": a.force_stance, "summary": a.summary,
    "quote": a.quote, "uncertain": a.uncertain, "in_crisis_window": a.in_crisis_window,
    "source_doc": a.doc_title, "url": a.url, "source": "APP",
})
f = pd.read_csv(frus_p, low_memory=False)
f = pd.DataFrame({
    "crisno": f.crisno, "date": f.date, "channel": "private", "speaker": "president",
    "president": f.president, "setting": f.setting, "stance": f.pres_stance.map(STANCE_FRUS),
    "category": f.pres_category, "stance_orig": f.pres_stance, "summary": f.summary,
    "quote": f.quote, "uncertain": f.uncertain, "in_crisis_window": f.in_crisis_window,
    "source_doc": f.vol + "/" + f.doc + " " + f.doc_title.fillna(""), "url": f.url, "source": "FRUS",
})
rows = pd.concat([a, f], ignore_index=True)
rows["date"] = pd.to_datetime(rows.date, errors="coerce")
rows = rows[rows.date.notna()].copy()
rows["stance"] = rows.stance.fillna("unclear")
rows["uncertain"] = rows.uncertain.fillna(False).astype(bool)
rows["own_words"] = (rows.channel == "public") & (rows.speaker == "president") | \
                    (rows.channel == "private") & (rows.setting != "reported_by_aide")

cr = pd.read_csv(cris_p).drop_duplicates("crisno")
cr["start"] = pd.to_datetime(cr.start_date)
cr["end"] = pd.to_datetime(cr.end_date)
rows = rows.merge(cr[["crisno", "crisname", "start", "end"]], on="crisno", how="left")
rows["in_window"] = (rows.date >= rows.start) & (rows.date <= rows.end)
rows = rows.sort_values(["crisno", "date", "channel"])
rows.drop(columns=["start", "end"]).to_csv(f"{out}/admin_timeline_rows.csv", index=False)


# ---------------------------------------------------------------- phases
def fmt(d, with_year=True):
    return d.strftime("%b %-d, %Y") if with_year else d.strftime("%b %-d")


def drange(a_, b_):
    if a_ == b_:
        return fmt(a_)
    if a_.year == b_.year:
        return f"{fmt(a_, False)} to {fmt(b_)}"
    return f"{fmt(a_)} to {fmt(b_)}"


def pick_example(g):
    """Representative passage: definite, certain, the President's own words, public first."""
    g = g.assign(_k=(g.uncertain.astype(int) * 4 + (~g.own_words).astype(int) * 2
                     + (g.channel != "public").astype(int)))
    return g.sort_values(["_k", "date"]).iloc[0]


MAX_PHASES = 10
phase_rows, blocks, daily_parts = [], [], []
for _, c in cr.sort_values("start").iterrows():
    cn, s, e = c.crisno, c.start, c.end
    dur = max(1, (e - s).days + 1)
    w = rows[(rows.crisno == cn) & rows.in_window]
    d = w[w.stance != "unclear"]
    binlen = max(1, math.ceil(dur / 40))
    phases = []
    if len(d):
        d = d.assign(bin=((d.date - s).dt.days // binlen))
        for b, g in d.groupby("bin"):
            st = g.stance.value_counts()
            top = st.index[0]
            cat = g[g.stance == top].category.value_counts().index[0]
            phases.append(dict(start=g.date.min(), end=g.date.max(), stance=top, category=cat, rows=g))
        # merge consecutive bins with the same stance
        merged = []
        for p in phases:
            if merged and merged[-1]["stance"] == p["stance"]:
                m = merged[-1]
                m["end"] = p["end"]; m["rows"] = pd.concat([m["rows"], p["rows"]])
            else:
                merged.append(dict(p))
        # cap the number of phases: fold the smallest phase into its larger neighbour
        while len(merged) > MAX_PHASES:
            i = min(range(len(merged)), key=lambda k: len(merged[k]["rows"]))
            j = i - 1 if i == len(merged) - 1 or (i > 0 and len(merged[i - 1]["rows"]) >= len(merged[i + 1]["rows"])) else i + 1
            a_, b_ = sorted([i, j])
            keep = merged[a_] if len(merged[a_]["rows"]) >= len(merged[b_]["rows"]) else merged[b_]
            new = dict(start=merged[a_]["start"], end=merged[b_]["end"], stance=keep["stance"],
                       rows=pd.concat([merged[a_]["rows"], merged[b_]["rows"]]))
            merged[a_:b_ + 1] = [new]
        for p in merged:  # recompute stance/category on the merged rows
            g = p["rows"]
            p["stance"] = g.stance.value_counts().index[0]
            p["category"] = g[g.stance == p["stance"]].category.value_counts().index[0]
        phases = merged

    lines = []
    for k, p in enumerate(phases, 1):
        g = p["rows"]
        ex_pub = g[g.channel == "public"]
        ex_pri = g[g.channel == "private"]
        exs = []
        for sub, lab in ((ex_pub, "public"), (ex_pri, "private, FRUS")):
            if len(sub):
                r = pick_example(sub[sub.category == p["category"]] if (sub.category == p["category"]).any() else sub)
                exs.append((lab, r))
        phase_rows.append(dict(
            crisno=cn, crisname=c.crisname, phase=k, start=p["start"].date(), end=p["end"].date(),
            stance=p["stance"], category=p["category"], n_public=int((g.channel == "public").sum()),
            n_private=int((g.channel == "private").sum()),
            share_force=round((g.stance == "force").mean(), 3), share_threat=round((g.stance == "threat").mean(), 3),
            share_restraint=round((g.stance == "restraint").mean(), 3),
            example_public=exs[0][1].summary if exs and exs[0][0] == "public" else "",
            example_public_url=exs[0][1].url if exs and exs[0][0] == "public" else "",
            example_private=next((r.summary for lab, r in exs if lab != "public"), ""),
            example_private_url=next((r.url for lab, r in exs if lab != "public"), ""),
        ))
        cnt = []
        if len(ex_pub): cnt.append(f"{len(ex_pub)} public")
        if len(ex_pri): cnt.append(f"{len(ex_pri)} private")
        line = (f"- {drange(p['start'], p['end'])}: {STANCE_TEXT[p['stance']]}; mostly "
                f"{CAT_TEXT.get(p['category'], p['category'].replace('_', ' '))} ({', '.join(cnt)} passages).")
        for lab, r in exs:
            line += f" e.g. {fmt(r.date)} ({lab}): {str(r.summary).strip()}"
        lines.append(line)

    pres = ", ".join(dict.fromkeys(w.president.dropna().astype(str))) or "n/a"
    force_init = (f"US force first used {pd.to_datetime(c.US_force_init).strftime('%b %-d, %Y')}"
                  if isinstance(c.US_force_init, str) else "no US use of force recorded")
    head = (f"Crisis: {c.crisname}, {fmt(s)} to {fmt(e)}. President(s): {pres}. "
            f"Highest US action (ICB): {c.escalation_label}; {force_init}.")
    if lines:
        body = ("The administration's position on using force, from the President's public statements "
                "and his private positions in FRUS:\n" + "\n".join(lines))
    else:
        body = "No coded presidential statements on force for this crisis window."
    n_pub = int((w.channel == "public").sum()); n_pri = int((w.channel == "private").sum())
    blocks.append(dict(crisno=int(cn), crisname=c.crisname, start=str(s.date()), end=str(e.date()),
                       n_public=n_pub, n_private=n_pri, n_phases=len(phases), text=head + "\n" + body))

    # daily series
    days = pd.date_range(s, e, freq="D")
    dd = pd.DataFrame({"crisno": cn, "date": days})
    for ch in ("public", "private"):
        for st_ in ("force", "threat", "restraint", "unclear"):
            cnts = w[(w.channel == ch) & (w.stance == st_)].groupby("date").size()
            dd[f"n_{ch}_{st_}"] = cnts.reindex(days, fill_value=0).values
    for ch in ("public", "private", "all"):
        sub = w[(w.stance != "unclear") & ((w.channel == ch) if ch != "all" else True)]
        num = sub.assign(v=sub.stance.map(POSTURE)).groupby("date").v.sum().reindex(days, fill_value=0)
        den = sub.groupby("date").size().reindex(days, fill_value=0)
        rn = num.rolling(14, min_periods=1).sum(); rd = den.rolling(14, min_periods=1).sum()
        dd[f"posture14_{ch}"] = (rn / rd).where(rd > 0).round(3).values
        dd[f"n14_{ch}"] = rd.values.astype(int)
    ph = np.full(len(days), np.nan)
    for k, p in enumerate(phases, 1):  # a day belongs to the latest phase that started on or before it
        ph[days >= p["start"]] = k
    dd["phase"] = ph
    daily_parts.append(dd)

pd.DataFrame(phase_rows).to_csv(f"{out}/admin_phases.csv", index=False)
pd.concat(daily_parts).to_csv(f"{out}/admin_daily.csv.gz", index=False)
with open(f"{out}/admin_context_blocks.jsonl", "w") as fh:
    for b in blocks:
        fh.write(json.dumps(b) + "\n")
with open(f"{out}/admin_context_blocks.md", "w") as fh:
    fh.write("# Administration position by crisis (draft context blocks)\n\n")
    for b in blocks:
        fh.write(f"## {b['crisno']} {b['crisname']}\n\n{b['text']}\n\n")
B = pd.DataFrame(blocks)
print(f"rows {len(rows)} (in window {int(rows.in_window.sum())}); crises {len(B)}; "
      f"with phases {int((B.n_phases > 0).sum())}; phases {len(phase_rows)}; "
      f"words per block median {int(B.text.str.split().str.len().median())}, max {int(B.text.str.split().str.len().max())}")
