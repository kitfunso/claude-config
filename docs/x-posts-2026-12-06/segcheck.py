import json, os, sys, random
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
import numpy as np
import torch
from sentence_transformers import SentenceTransformer

path, nq, seed, RULE = sys.argv[1], int(sys.argv[2]), 7, sys.argv[3]
data = json.load(open(path, encoding="utf-8"))
random.Random(seed).shuffle(data)
data = data[:nq]
dev = "cuda" if torch.cuda.is_available() else "cpu"
model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device=dev)

def toks(t: str) -> int:
    return int(len(t.split()) * 1.33) + 1

within, across = [], []
res = {B: {"cuts": 0, "at_session": 0, "buffers_with_session_edge": 0} for B in (256, 512, 1024, 2048)}
for q in data:
    users = []
    for si, sess in enumerate(q["haystack_sessions"]):
        for m in sess:
            if m["role"] == "user":
                users.append((si, m["content"]))
    emb = model.encode([u[1] for u in users], batch_size=128, normalize_embeddings=True, convert_to_numpy=True)
    sims = (emb[:-1] * emb[1:]).sum(1)
    cross = np.array([users[i][0] != users[i + 1][0] for i in range(len(users) - 1)])
    within += sims[~cross].tolist()
    across += sims[cross].tolist()
    for B in res:
        start = 0
        while start < len(users) - 1:
            acc, end = 0, start
            while end < len(users) and acc <= B:
                acc += toks(users[end][1]); end += 1
            if end >= len(users):
                break
            idx = list(range(start, end - 1))
            if not idx:
                start = end; continue
            s = sims[idx]
            chosen = None
            for tau in np.arange(0.20, 0.5001, 0.05):
                hits = [i for i, v in zip(idx, s) if v < tau]
                if hits:
                    chosen = {"lowest": min(hits, key=lambda i: sims[i]), "earliest": hits[0], "latest": hits[-1]}[RULE]
                    break
            if chosen is None:
                chosen = idx[int(np.argmin(s))]
            res[B]["cuts"] += 1
            res[B]["at_session"] += int(cross[chosen])
            res[B]["buffers_with_session_edge"] += int(cross[idx].any())
            start = chosen + 1
w, a = np.array(within), np.array(across)
print(json.dumps({"rule": RULE, "device": dev, "questions": nq, "user_pairs_within": len(w), "user_pairs_across": len(a),
                  "sim_within_median": round(float(np.median(w)), 3), "sim_across_median": round(float(np.median(a)), 3),
                  "within_below_0.2": round(float((w < 0.2).mean()), 3), "across_below_0.2": round(float((a < 0.2).mean()), 3),
                  "cuts_by_B": {B: {**v, "share_at_session_boundary": round(v["at_session"] / max(v["cuts"], 1), 3),
                                    "segments_per_conversation": round(v["cuts"] / nq + 1, 1)} for B, v in res.items()}}))
