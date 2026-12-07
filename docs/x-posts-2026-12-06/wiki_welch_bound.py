import itertools, statistics, sys
from scipy import stats
def sds(mean, lo, hi, n=5, step=0.002):
    s = mean*n - lo - hi
    out = []
    grid = [lo + i*step for i in range(int((hi-lo)/step)+1)]
    for a in grid:
        for b in grid:
            c = s - a - b
            if lo <= c <= hi:
                out.append(statistics.stdev([lo, hi, a, b, c]))
    return min(out), max(out)
rows = {"GPT-6 Luna": ((0.442,0.353,0.543),(0.56,0.463,0.633)), "Haiku 5.5": ((0.293,0.263,0.315),(0.427,0.123,0.578)), "GPT-6.1 Sol": ((0.676,0.643,0.698),(0.715,0.673,0.745))}
for m,(r,w) in rows.items():
    ra, wa = sds(*r), sds(*w)
    ps = []
    for s1 in ra:
        for s2 in wa:
            ps.append(stats.ttest_ind_from_stats(w[0], s2, 5, r[0], s1, 5, equal_var=False).pvalue)
    print(m, "raw sd", [round(x,3) for x in ra], "wiki sd", [round(x,3) for x in wa], "welch p range", round(min(ps),3), round(max(ps),3))
