"""Day-by-day congressional stance on force, Cuban Missile Crisis (crisis 196), Jul 18 - Oct 31 1962.

Input : cmc_full_positions.csv (cmc_full_merge.py output; wording-fight rule applied)
Output: OUTDIR/cmc_daily_sentiment.{png,pdf} and cmc_daily_sentiment.csv

Unit = lawmaker-day: each identified lawmaker counts once per day, with the most common definite
stance (hawk / supports_admin / dove) across that day's statements in any medium; ties = mixed
(left out of the plot). Roll-call votes are excluded (they are not statements).

usage: python3 cmc_daily_plot.py cmc_full_positions.csv OUTDIR
"""
import sys, os
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)

p = pd.read_csv(src, low_memory=False)
p = p[(p.in_scope == True) & (p.medium != "VOTE") & p.icpsr.notna()
      & p.stance.isin(["hawk", "supports_admin", "dove"])].copy()
p["d"] = pd.to_datetime(p.date)


def modal(s):
    vc = s.value_counts()
    top = vc[vc == vc.max()].index.tolist()
    return top[0] if len(top) == 1 else "mixed"


ld = (p.groupby(["d", "icpsr"])
        .agg(stance=("stance", modal), party=("party", "first"),
             media=("medium", lambda x: "+".join(sorted(set(x)))))
        .reset_index())

days = pd.date_range("1962-08-20", "1962-10-31", freq="D")
cnt = ld.groupby(["d", "stance"]).size().unstack(fill_value=0).reindex(days, fill_value=0)
for c in ["hawk", "supports_admin", "dove", "mixed"]:
    if c not in cnt:
        cnt[c] = 0


def rolling_share(frame, win=7, min_n=8):
    c = frame.groupby(["d", "stance"]).size().unstack(fill_value=0).reindex(days, fill_value=0)
    for k in ["hawk", "supports_admin", "dove"]:
        if k not in c:
            c[k] = 0
    h = c["hawk"].rolling(win, center=True, min_periods=1).sum()
    n = (c[["hawk", "supports_admin", "dove"]].sum(axis=1)).rolling(win, center=True, min_periods=1).sum()
    s = (h / n).where(n >= min_n)
    return s, n


share_all, n_all = rolling_share(ld)  # min 8 lawmaker-days in the window
share_r, n_r = rolling_share(ld[ld.party == "R"], min_n=8)
share_d, n_d = rolling_share(ld[ld.party == "D"], min_n=8)

table = pd.DataFrame({
    "date": days.date, "hawk": cnt["hawk"].values, "supports_admin": cnt["supports_admin"].values,
    "dove": cnt["dove"].values, "mixed": cnt["mixed"].values,
    "hawk_share_7d_all": share_all.round(3).values, "n_7d_all": n_all.values,
    "hawk_share_7d_R": share_r.round(3).values, "hawk_share_7d_D": share_d.round(3).values,
})
table.to_csv(f"{out}/cmc_daily_sentiment.csv", index=False)

# ---- style (reference palette: diverging red <-> blue, gray midpoint; recessive chrome)
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
C_HAWK, C_SUPP, C_DOVE = "#dc3c3d", "#b4b4b4", "#257de0"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": AXIS,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2})

fig, (a0, a1, a2) = plt.subplots(3, 1, figsize=(11, 7.6), sharex=True,
                                 gridspec_kw={"height_ratios": [0.36, 1.15, 1], "hspace": 0.08})

x = mdates.date2num(days)
w = 0.78
b0 = cnt["dove"].values
b1 = b0 + cnt["supports_admin"].values
a1.bar(x, cnt["dove"], w, color=C_DOVE, edgecolor="white", linewidth=0.6, label="Dove (wants less force than Kennedy)")
a1.bar(x, cnt["supports_admin"], w, bottom=b0, color=C_SUPP, edgecolor="white", linewidth=0.6,
       label="Supports the administration")
a1.bar(x, cnt["hawk"], w, bottom=b1, color=C_HAWK, edgecolor="white", linewidth=0.6,
       label="Hawk (wants more force than Kennedy)")
a1.set_ylabel("Lawmakers taking a stance that day")
a1.set_ylim(0, 88)
h_, l_ = a1.get_legend_handles_labels()
a1.legend(h_[::-1], l_[::-1], loc="upper left", frameon=False, fontsize=8.5, labelcolor=INK)  # same order as the stack

a2.plot(x, share_r * 100, color=INK2, lw=1.4, ls="-")
a2.plot(x, share_d * 100, color=INK2, lw=1.4, ls=(0, (4, 2.5)))
a2.plot(x, share_all * 100, color=INK, lw=2.4)
a2.axhline(50, color=AXIS, lw=0.8)
a2.set_ylim(0, 100)
a2.set_ylabel("Hawks, % of lawmakers with a stance\n(7-day centred window)")


def _unused_end_label(series, text, color, dy=0):
    s = series.dropna()
    if len(s):
        a2.annotate(text, (mdates.date2num(s.index[-1]), s.iloc[-1] * 100), xytext=(4, dy),
                    textcoords="offset points", va="center", fontsize=8.5, color=color)


def dnum(d):
    return mdates.date2num(pd.Timestamp(d))


a2.text(dnum("1962-09-27"), 97, "Republicans", fontsize=8.5, color=INK2, va="bottom")
a2.text(dnum("1962-09-25"), 75, "All lawmakers", fontsize=8.5, color=INK, fontweight="bold")
a2.text(dnum("1962-09-23"), 21, "Democrats", fontsize=8.5, color=INK2)
a2.text(dnum("1962-10-17"), 96, "Congress adjourned Oct 13,\nso few statements after it.\nWindows with fewer than 8\nlawmaker-days are not drawn.",
        fontsize=7.5, color=INK2, va="top")

# (date, label, row in the event strip, alignment)
events = [("1962-09-04", "Sep 4: Kennedy warns USSR", 3, "left"),
          ("1962-09-13", "Sep 13: Kennedy press conference", 2, "left"),
          ("1962-09-20", "Sep 20: Senate passes Cuba resolution, 86-1", 1, "left"),
          ("1962-09-26", "Sep 26: House passes it, 384-7", 0, "left"),
          ("1962-10-13", "Oct 13: Congress adjourns", 2, "left"),
          ("1962-10-16", "Oct 16: Kennedy shown missile photos", 1, "left"),
          ("1962-10-22", "Oct 22: Quarantine speech", 0, "left"),
          ("1962-10-28", "Oct 28: Khrushchev agrees to withdraw", 3, "right")]
a0.set_ylim(0, 4)
a0.axis("off")
for d, t, row, ha in events:
    xd = dnum(d)
    for a in (a1, a2):
        a.axvline(xd, color=AXIS, lw=0.7, ls=":", zorder=0)
    a0.plot([xd, xd], [0, row + 0.55], color=AXIS, lw=0.7, ls=":")
    a0.text(xd + (0.3 if ha == "left" else -0.3), row + 0.55, t, ha=ha, va="center", fontsize=7.5, color=INK2,
            bbox=dict(facecolor="white", edgecolor="none", pad=1.2))

for a in (a1, a2):
    a.grid(axis="y", color=GRID, lw=0.6)
    a.set_axisbelow(True)
    for s in ("top", "right"):
        a.spines[s].set_visible(False)
a2.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO))
a2.xaxis.set_major_formatter(mdates.DateFormatter("%b %-d"))
a2.set_xlim(x[0] - 0.6, x[-1] + 0.6)

n_ld = int(cnt[["hawk", "supports_admin", "dove"]].values.sum())
fig.suptitle("Cuban Missile Crisis: congressional stance on force, day by day (Aug 20 - Oct 31, 1962)",
             x=0.07, ha="left", fontsize=12, color=INK, y=0.988)
fig.text(0.07, 0.95,
         "Stance is relative to the administration's policy. Each lawmaker counts once per day, with the most common stance "
         "across that day's statements in any\nmedium (floor speeches, hearings, executive sessions, White House tapes, FRUS, "
         f"CQ, NYT). {n_ld} lawmaker-days; {int(cnt['mixed'].sum())} tied days and roll-call votes are left out.",
         fontsize=8, color=INK2, va="top")
fig.subplots_adjust(left=0.08, right=0.97, top=0.905, bottom=0.06)
fig.savefig(f"{out}/cmc_daily_sentiment.png", dpi=200)
fig.savefig(f"{out}/cmc_daily_sentiment.pdf")
print(table[table[["hawk", "supports_admin", "dove"]].sum(axis=1) > 0].to_string(index=False))
