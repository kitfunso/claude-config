import json, sys, statistics as st
from scipy import stats
D = sys.argv[1]
use = json.loads(open(D + "/usage.jsonl").readline())
rows = [json.loads(l) for l in open(D + "/e2e.jsonl")]
row = next(r for r in rows if r.get("kind") == "e2e-diff" and r["arm"] == "live-hooks" and r["against"] == "hooks-off")
b = use["bash"]
for m in ("call_gap_paired", "pre_dispatch_paired"):
    d, (lo, hi) = row[m]["diff"], row[m]["ci95"]
    print(m, "ms", d, "hours/week", round(d * b / 3.6e6, 2), "interval", round(lo * b / 3.6e6, 2), round(hi * b / 3.6e6, 2))
R = [r for r in rows if r.get("kind") == "e2e-run"]
k = {(r["batch"], r["arm"], r["rep"]): r for r in R}
g = [st.fmean(k[(bt, "6-native-hooks", rp)]["pre_dispatch_ms"]) - st.fmean(k[(bt, "1-native-hook", rp)]["pre_dispatch_ms"])
     for (bt, a, rp) in k if a == "6-native-hooks" and (bt, "1-native-hook", rp) in k]
sd = st.stdev(g)
for n in (8, 12, 46):
    print("6-vs-1 pre-start gap", round(st.fmean(g), 1), "sd", round(sd, 1), "pairs", n, "half-width", round(stats.t.ppf(.975, n - 1) * sd / n ** .5, 1))
