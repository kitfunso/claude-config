import json, os, sys, random
os.environ["HF_HUB_OFFLINE"] = "1"; os.environ["TRANSFORMERS_OFFLINE"] = "1"
import numpy as np, torch
from sentence_transformers import SentenceTransformer
path, nq, B = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
budgets = [int(x) for x in sys.argv[4].split(",")]
data = json.load(open(path, encoding="utf-8")); random.Random(7).shuffle(data); data = data[:nq]
model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cuda" if torch.cuda.is_available() else "cpu")
toks = lambda t: int(len(t.split()) * 1.33) + 1
def cuts(users, sims, cross, rule):
    out, start = [], 0
    while start < len(users) - 1:
        acc, end = 0, start
        while end < len(users) and acc <= B:
            acc += toks(users[end][1]); end += 1
        if end >= len(users): break
        idx = list(range(start, end - 1))
        if not idx: start = end; continue
        if rule == "session":
            c = [i for i in idx if cross[i]]
            if c: chosen = c[-1]
            else:
                j = end - 1
                while j < len(users) - 1 and not cross[j]: j += 1
                if j >= len(users) - 1: break
                chosen = j
        else:
            chosen = None
            for tau in np.arange(0.20, 0.5001, 0.05):
                h = [i for i in idx if sims[i] < tau]
                if h: chosen = h[-1]; break
            if chosen is None: chosen = idx[int(np.argmin(sims[idx]))]
        out.append(chosen); start = chosen + 1
    return out
perq = {b: [] for b in budgets}
res = {b: {"q": 0, "same_group": 0, "same_group_hits_differ": 0, "hits_differ": 0, "gap_sum": 0} for b in budgets}
sizes = {"session": [], "topic": [], "plain": [], "message": [], "fixed": []}
allh = {r: {b: [] for b in budgets} for r in ("session","topic","plain","message","fixed")}
USED = {}
perp = {b: [] for b in budgets}; perps = {b: [] for b in budgets}
for q in data:
    msgs = [(si, m["role"], m["content"], bool(m.get("has_answer"))) for si, s in enumerate(q["haystack_sessions"]) for m in s]
    upos = [k for k, m in enumerate(msgs) if m[1] == "user"]
    users = [(msgs[k][0], msgs[k][2]) for k in upos]
    if len(users) < 3: continue
    ue = model.encode([u[1] for u in users], batch_size=128, normalize_embeddings=True, convert_to_numpy=True)
    sims = (ue[:-1] * ue[1:]).sum(1)
    cross = np.array([users[i][0] != users[i + 1][0] for i in range(len(users) - 1)])
    me = model.encode([m[2] for m in msgs], batch_size=128, normalize_embeddings=True, convert_to_numpy=True)
    qe = model.encode([q["question"]], normalize_embeddings=True, convert_to_numpy=True)[0]
    msim = me @ qe
    ev = [k for k, m in enumerate(msgs) if m[3]]
    arms = {}
    for rule in ("session", "topic", "plain", "message", "fixed"):
        if rule == "plain":
            unit = np.array([m[0] for m in msgs]); n = int(unit.max()) + 1
        elif rule == "message":
            unit = np.arange(len(msgs)); n = len(msgs)
        elif rule == "fixed":
            target = sizes["topic"][-1][1]; unit = np.zeros(len(msgs), dtype=int); u = 0; acc = 0
            for k in range(len(msgs)):
                unit[k] = u; acc += toks(msgs[k][2])
                if acc >= target: u += 1; acc = 0
            n = int(unit.max()) + 1
        else:
            bounds = [upos[c + 1] for c in cuts(users, sims, cross, rule)]
            unit = np.zeros(len(msgs), dtype=int); u = 0; bset = set(bounds)
            for k in range(len(msgs)):
                if k in bset: u += 1
                unit[k] = u
            n = u + 1
        size = np.zeros(n); score = np.full(n, -9.0)
        for k, m in enumerate(msgs):
            size[unit[k]] += toks(m[2]); score[unit[k]] = max(score[unit[k]], msim[k])
        sizes[rule].append((n, float(size.mean())))
        order = np.argsort(-score)
        group = sorted(sorted(k for k in ev if unit[k] == g) for g in set(unit[k] for k in ev))
        hits = {}; usedd = {}
        for b in budgets:
            got, used = set(), 0
            for g in order:
                if used + size[g] > b and used > 0: break
                used += size[g]; got.add(g)
            hits[b] = sum(1 for k in ev if unit[k] in got); usedd[b] = used
        arms[rule] = (group, hits)
        for b in budgets: allh[rule][b].append(hits[b]); USED.setdefault((rule, b), []).append(usedd[b])
    for b in budgets:
        r = res[b]; r["q"] += 1
        same = arms["session"][0] == arms["topic"][0]
        diff = arms["session"][1][b] != arms["topic"][1][b]
        r["same_group"] += same; r["hits_differ"] += diff; r["same_group_hits_differ"] += same and diff
        r["gap_sum"] += arms["topic"][1][b] - arms["session"][1][b]
        perq[b].append(arms["topic"][1][b] - arms["session"][1][b])
        perp[b].append(arms["topic"][1][b] - arms["plain"][1][b]); perps[b].append(arms["session"][1][b] - arms["plain"][1][b])
rng=np.random.default_rng(7)
ci={}
for b in budgets:
    g=np.array(perq[b]); bs=[g[rng.integers(0,len(g),len(g))].sum() for _ in range(5000)]
    ci[b]=[int(g.sum()), float(np.percentile(bs,2.5)), float(np.percentile(bs,97.5))]
print(json.dumps({"gap_sum_ci95": ci}))
from scipy.stats import binomtest
for name, P in (("topic_minus_session", perq), ("topic_minus_plain", perp), ("session_minus_plain", perps)):
    out = {}
    for b in budgets:
        g = np.array(P[b]); r2 = np.random.default_rng(7); bs = [g[r2.integers(0, len(g), len(g))].sum() for _ in range(5000)]
        up, down = int((g > 0).sum()), int((g < 0).sum())
        out[b] = {"sum": int(g.sum()), "ci95": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))], "up": up, "down": down, "sign_p": round(binomtest(up, up + down).pvalue, 4) if up + down else None}
    print(json.dumps({"kind": name, **out}))
print(json.dumps({"B": B, "questions": nq, "units_per_conv": {k: round(float(np.mean([s[0] for s in v])), 1) for k, v in sizes.items()},
                  "mean_unit_tokens": {k: round(float(np.mean([s[1] for s in v]))) for k, v in sizes.items()}, "by_budget": res}))

out={}
for b in budgets:
    row={r:int(np.sum(allh[r][b])) for r in allh}
    for o in ("fixed","message","plain","session"):
        g=np.array(allh["topic"][b])-np.array(allh[o][b]); r3=np.random.default_rng(11)
        bs=[g[r3.integers(0,len(g),len(g))].sum() for _ in range(5000)]
        row["topic-"+o]=[int(g.sum()),float(np.percentile(bs,2.5)),float(np.percentile(bs,97.5)),int((g>0).sum()),int((g<0).sum())]
    out[b]=row
print(json.dumps({"kind":"r20_five_arms","by_budget":out,"units_per_conv":{k: round(float(np.mean([x[0] for x in v])), 1) for k, v in sizes.items()},"mean_unit_tokens":{k: round(float(np.mean([x[1] for x in v]))) for k, v in sizes.items()}}))
print(json.dumps({"kind": "tokens_read", "by_budget": {b: {r: {"mean_tokens": round(float(np.mean(USED[(r, b)]))), "share_over_budget": round(float(np.mean(np.array(USED[(r, b)]) > b)), 3), "hits": int(np.sum(allh[r][b]))} for r in allh} for b in budgets}}))
