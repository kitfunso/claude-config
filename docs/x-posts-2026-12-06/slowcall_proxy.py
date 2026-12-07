import json, sys
R = [json.loads(l) for l in open(sys.argv[1]) if '"e2e-run"' in l]
nh = [r for r in R if r["arm"] in ("hooks-off", "0-native-hooks")]
one = [r for r in R if r["arm"] in ("1-native-hook", "1-node-hook", "1-python-hook")]
n = sum(len(r["call_gap_ms"]) for r in nh)
slow = sum(x > 1000 for r in nh for x in r["after_dispatch_ms"])
gap = sum(y > 1500 for r in nh for y in r["call_gap_ms"])
both = sum(1 for r in nh for x, y in zip(r["after_dispatch_ms"], r["call_gap_ms"]) if x > 1000 and y > 1500)
print(json.dumps({"no_hook_calls": n, "after_dispatch_over_1s": slow, "call_gap_over_1_5s": gap, "both": both,
                  "p_no_slow_in_27_calls": round((1 - gap / n) ** 27, 4),
                  "one_hook_slow": sum(x > 1000 for r in one for x in r["after_dispatch_ms"]),
                  "one_hook_calls": sum(len(r["after_dispatch_ms"]) for r in one)}))
