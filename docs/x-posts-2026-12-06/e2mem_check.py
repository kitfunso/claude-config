import json
import math
import sys

N_EVAL = 200
N_FULL = 500
MESSAGES_PER_CONVERSATION = 493.5
SESSIONS_PER_CONVERSATION = 47.7
RAW_TOKENS_K = 116.7
SAME_RESULT = {"t2 Cos-sim", "t3 E2Mem", "t4 E2Mem"}
FIGURE4_READ_FROM_PLOT = {"turn-level": 65.4, "fixed 2048-token chunk": 70.2, "semantic": 78.2}
FIGURE4_CALLS = {"turn-level": 13257, "fixed 2048-token chunk": 58.2, "semantic": 54.7}
FIGURE4_MEMORY_K = {"turn-level": 150, "fixed 2048-token chunk": 45.2, "semantic": 42.12}

ACCURACY = {
    "t1 FullText": 60.6, "t1 Naive RAG": 60.4, "t1 LightMem": 71.6, "t1 A-Mem": 74.1, "t1 MemAgent-7B": 31.2,
    "t1 Mem-alpha-4B": 41.2, "t1 E2Mem w/o RL": 77.7, "t1 E2Mem-4B w/ RL": 78.2,
    "t2 LLM-parsed": 78.6, "t2 Attention-based": 77.9, "t2 Cos-sim": 78.2,
    "t3 Mem-alpha": 71.6, "t3 E2Mem w/ Format": 72.8, "t3 E2Mem": 78.2,
    "t4 r_out only": 72.6, "t4 +r_eff": 73.2, "t4 +r_quality": 77.8, "t4 E2Mem": 78.2, "t4 higher alpha": 78.4,
    "t4 higher beta": 74.6,
    "t6 4o-mini FullText": 41.0, "t6 4o-mini RAG": 57.0, "t6 4o-mini LightMem": 67.1, "t6 4o-mini A-Mem": 62.6,
    "t6 4o-mini E2Mem w/o RL": 71.0, "t6 Gemini FullText": 59.0, "t6 Gemini Naive RAG": 56.2,
    "t6 Gemini LightMem": 75.0, "t6 Gemini A-Mem": 72.5, "t6 Gemini E2Mem w/o RL": 79.8,
}

PAIRS = (
    ("t1 E2Mem-4B w/ RL", "t1 E2Mem w/o RL", "the post's RL gain"),
    ("t4 E2Mem", "t4 r_out only", "dense turn rewards against outcome reward only"),
    ("t2 LLM-parsed", "t2 Cos-sim", "LLM boundaries against cosine boundaries"),
    ("t4 higher alpha", "t4 E2Mem", "higher alpha against the default reward weights"),
    ("t6 Gemini E2Mem w/o RL", "t1 E2Mem-4B w/ RL", "training-free Gemini 2.0 Flash against the RL 4B model"),
    ("t1 E2Mem-4B w/ RL", "t6 4o-mini E2Mem w/o RL", "the RL 4B model against training-free GPT-4o-mini"),
    ("t1 E2Mem-4B w/ RL", "t1 A-Mem", "RL 4B against the best Table 1 baseline"),
    ("t6 Gemini E2Mem w/o RL", "t6 Gemini LightMem", "training-free against LightMem, both on Gemini"),
    ("t1 E2Mem-4B w/ RL", "t1 FullText", "RL 4B against full text"),
    ("t1 E2Mem-4B w/ RL", "t1 Naive RAG", "RL 4B against naive RAG"),
    ("t1 E2Mem-4B w/ RL", "t1 LightMem", "RL 4B against LightMem"),
    ("t1 E2Mem-4B w/ RL", "t1 Mem-alpha-4B", "RL 4B against Mem-alpha"),
    ("t1 E2Mem-4B w/ RL", "t1 MemAgent-7B", "RL 4B against MemAgent"),
    ("t6 Gemini E2Mem w/o RL", "t6 Gemini FullText", "training-free against full text, both on Gemini"),
    ("t6 4o-mini E2Mem w/o RL", "t6 4o-mini LightMem", "training-free against LightMem, both on GPT-4o-mini"),
    ("t6 4o-mini E2Mem w/o RL", "t6 4o-mini FullText", "training-free against full text, both on GPT-4o-mini"),
    ("t6 4o-mini E2Mem w/o RL", "t6 4o-mini RAG", "training-free against naive RAG, both on GPT-4o-mini"),
    ("t6 Gemini E2Mem w/o RL", "t6 Gemini Naive RAG", "training-free against naive RAG, both on Gemini"),
    ("t3 E2Mem", "t3 E2Mem w/ Format", "free-form writer against Mem-alpha's fixed format"),
    ("t3 E2Mem", "t3 Mem-alpha", "E2Mem against Mem-alpha in Table 3"),
    ("t1 LightMem", "t1 FullText", "LightMem against full text in Table 1"),
    ("t1 LightMem", "t1 Naive RAG", "LightMem against naive RAG in Table 1"),
    ("t6 4o-mini LightMem", "t6 4o-mini FullText", "LightMem against full text, both on GPT-4o-mini"),
    ("t6 4o-mini LightMem", "t6 4o-mini RAG", "LightMem against naive RAG, both on GPT-4o-mini"),
    ("t6 Gemini LightMem", "t6 Gemini FullText", "LightMem against full text, both on Gemini"),
    ("t6 Gemini LightMem", "t6 Gemini Naive RAG", "LightMem against naive RAG, both on Gemini"),
    ("t1 FullText", "t1 MemAgent-7B", "full text against MemAgent in Table 1"),
    ("t1 Naive RAG", "t1 MemAgent-7B", "naive RAG against MemAgent in Table 1"),
    ("t1 FullText", "t1 Mem-alpha-4B", "full text against Mem-alpha in Table 1"),
    ("t1 Naive RAG", "t1 Mem-alpha-4B", "naive RAG against Mem-alpha in Table 1"),
    ("t1 A-Mem", "t1 FullText", "A-Mem against full text in Table 1"),
    ("t1 A-Mem", "t1 Naive RAG", "A-Mem against naive RAG in Table 1"),
    ("t6 4o-mini A-Mem", "t6 4o-mini FullText", "A-Mem against full text, both on GPT-4o-mini"),
    ("t6 4o-mini A-Mem", "t6 4o-mini RAG", "A-Mem against naive RAG, both on GPT-4o-mini"),
    ("t6 Gemini A-Mem", "t6 Gemini FullText", "A-Mem against full text, both on Gemini"),
    ("t6 Gemini A-Mem", "t6 Gemini Naive RAG", "A-Mem against naive RAG, both on Gemini"),
    ("t3 Mem-alpha", "t1 FullText", "Table 3's Mem-alpha against Table 1's full text"),
    ("t3 Mem-alpha", "t1 Naive RAG", "Table 3's Mem-alpha against Table 1's naive RAG"),
)


def gap(a: float, b: float, n: int = N_EVAL) -> dict:
    p1, p2 = a / 100, b / 100
    pooled = (p1 + p2) / 2
    z = (p1 - p2) / math.sqrt(pooled * (1 - pooled) * 2 / n)
    half = 1.96 * math.sqrt(p1 * (1 - p1) / n + p2 * (1 - p2) / n)
    return {"gap_points": round(a - b, 1), "ci95_points": [round((p1 - p2 - half) * 100, 1),
                                                           round((p1 - p2 + half) * 100, 1)],
            "z": round(z, 2), "p_two_sided": round(math.erfc(abs(z) / math.sqrt(2)), 3)}


def emit(**row: object) -> None:
    sys.stdout.write(json.dumps(row) + "\n")


def main() -> None:
    distinct = {name: value for name, value in ACCURACY.items() if name not in SAME_RESULT}
    whole = {name: value for name, value in distinct.items() if (value * 2) == int(value * 2)}
    emit(kind="granularity", n_eval=N_EVAL, rule="k of 200 correct gives a percent ending in .0 or .5",
         note="the RL result 78.2 appears in Tables 1 to 4 and is counted once",
         possible=sorted(whole), impossible=sorted(set(distinct) - set(whole)),
         impossible_count=len(distinct) - len(whole), total=len(distinct))
    fits_full = {name: value for name, value in distinct.items() if round(value * 10) % 2 == 0}
    emit(kind="granularity", n_eval=N_FULL, rule="k of 500 correct gives a percent that is a multiple of 0.2",
         note="LongMemEval-S has 500 questions; the paper states 200 test queries (p. 11)",
         fits=len(fits_full), total=len(distinct), misfits=sorted(set(distinct) - set(fits_full)))
    for name, value in FIGURE4_READ_FROM_PLOT.items():
        if name != "semantic":
            emit(kind="two-proportion", label=f"Figure 4, semantic against {name} (red line vertices of the "
                 "vector plot, to 0.1)", a="semantic", a_pct=78.2, b=name, b_pct=value, n_each=N_EVAL,
                 **gap(78.2, value), p_if_n500=gap(78.2, value, N_FULL)["p_two_sided"])
    emit(kind="figure4-arms", calls=FIGURE4_CALLS, memory_k=FIGURE4_MEMORY_K, raw_k=RAW_TOKENS_K,
         turn_level_calls_per_message=round(FIGURE4_CALLS["turn-level"] / MESSAGES_PER_CONVERSATION, 1),
         turn_level_memory_over_raw=FIGURE4_MEMORY_K["turn-level"] > RAW_TOKENS_K)
    for a, b, label in PAIRS:
        emit(kind="two-proportion", label=label, a=a, a_pct=ACCURACY[a], b=b, b_pct=ACCURACY[b], n_each=N_EVAL,
             **gap(ACCURACY[a], ACCURACY[b]), p_if_n500=gap(ACCURACY[a], ACCURACY[b], N_FULL)["p_two_sided"])
    emit(kind="memory-tokens", raw_k=116.7, without_rl_k=44.7, with_rl_k=42.1,
         rl_saving_pct=round((44.7 - 42.1) / 44.7 * 100, 1), with_rl_vs_raw_pct=round(42.1 / 116.7 * 100, 1),
         compression_x=round(116.7 / 42.1, 2),
         text_claim="lowering memory tokens by over 60% compared to the heuristic initialization (p. 7)")
    emit(kind="without-rl-rows", table1=(77.7, 44.7), table6_gpt4o_mini=(71.0, 27.8), table6_gemini=(79.8, 50.8),
         matches_table6=False)
    rows = {"t1 w/ RL": (54.7, 131.4, 56.3), "t1 w/o RL": (49.2, 133.5, 57.4), "t6 4o-mini": (46.3, 155.9, 38.5),
            "t6 Gemini": (46.9, 132.0, 66.4)}
    emit(kind="write-cost-per-conversation", rows={k: dict(zip(("calls", "input_k", "output_k"), v))
                                                   for k, v in rows.items()},
         calls_range=[min(v[0] for v in rows.values()), max(v[0] for v in rows.values())],
         input_k_range=[min(v[1] for v in rows.values()), max(v[1] for v in rows.values())], a_mem_calls=989.3,
         messages_per_conversation=MESSAGES_PER_CONVERSATION,
         unit_note="Table 5's 493.5 turns are messages (user and assistant each count once)",
         calls_per_message_range=[round(min(v[0] for v in rows.values()) / MESSAGES_PER_CONVERSATION, 3),
                               round(max(v[0] for v in rows.values()) / MESSAGES_PER_CONVERSATION, 3)],
         a_mem_calls_per_message=round(989.3 / MESSAGES_PER_CONVERSATION, 2), figure4_turn_level_calls=13257,
         sessions_per_conversation=SESSIONS_PER_CONVERSATION,
         calls_per_session_range=[round(min(v[0] for v in rows.values()) / SESSIONS_PER_CONVERSATION, 2),
                                  round(max(v[0] for v in rows.values()) / SESSIONS_PER_CONVERSATION, 2)],
         mem0_calls_per_message=1, mem0_over_rl_x=round(MESSAGES_PER_CONVERSATION / 54.7, 1),
         a_mem_over_rl_x=round(989.3 / 54.7, 1), raw_tokens_k_per_rl_call=round(117 / 54.7, 2),
         token_note="the paper counts input and output tokens over the entire interaction (p. 12)")
    emit(kind="internal-inconsistency", mem_alpha_acc={"table1": 41.2, "table3": 71.6},
         mem_alpha_memory_pct_of_raw={"table1": round(40.2 / 116.7 * 100, 1), "table3": 55.21},
         eval_set={"p11_text": {"sessions": 50, "tokens_k": 110}, "table5": {"sessions": 47.7, "tokens_k": 117}},
         without_rl_model={"table1_caption": "Qwen3-4B", "p7_text": "closed-source variant",
                           "appendix_b": "GPT-4o-mini and Gemini 2.0 Flash"})

    emit(kind="headline-gains", vs_a_mem=round(78.2 - 74.1, 1), vs_memagent=round(78.2 - 31.2, 1),
         claim="4.1% to 47.0% gains", unit="percentage points against the best and worst Table 1 baseline")


if __name__ == "__main__":
    main()
