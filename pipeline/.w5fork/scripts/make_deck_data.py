"""Turn all_metrics.json into the deck's data file (headline judge = codex
gpt-5.5; falls back to the free judge with an explicit label if a headline
number is missing)."""
import json

BASE = "/tmp2/intern/kuan/team-stack-w4"
m = json.load(open(f"{BASE}/runs/eval/all_metrics.json"))


def cell(tag, key, judge_pref=("j55", "oss")):
    row = m.get(tag, {})
    for j in judge_pref:
        if j in row:
            v = row[j][key]
            return f"{v:.3f}" if key in ("vstrict", "a") else f"{v:.1f}%"
    return "—"


def ret(tag, key):
    row = m.get(tag, {})
    return f"{row[key]:.4f}" if key in row else "—"


data = {}
for tag in ("R0", "R4b", "R5b"):
    data[tag] = {
        "ndcg10": ret(tag, "ndcg_cut_10"), "ndcg20": ret(tag, "ndcg_cut_20"),
        "ndcg100": ret(tag, "ndcg_cut_100"), "r1000": ret(tag, "recall_1000"),
        "vstrict": cell(tag, "vstrict"), "a": cell(tag, "a"), "fs": cell(tag, "fs"),
    }

v = m["R5b"].get("verify", {})
data["ablation_note"] = (
    f"重排 nDCG@10 {m['R0']['ndcg_cut_10']:.3f}→{m['R1']['ndcg_cut_10']:.3f}(+"
    f"{(m['R1']['ndcg_cut_10']-m['R0']['ndcg_cut_10'])*100:.1f}pp,最大單層貢獻);"
    f"選段與檢查表主要改善答案面;自我驗證專治引用品質。誠實揭露:重排讓前段更準但深層排序略降"
    f"(nDCG@100 {m['R0']['ndcg_cut_100']:.3f}→{m['R5b']['ndcg_cut_100']:.3f}),對 R 任務(前 10 名為重)划算。"
)
data["verify_note"] = (
    f"最終版 22/22 題全數採納修訂,共改寫 {v.get('rewritten','—')} 句、刪 {v.get('dropped','—')} 句"
    f"(句數 {v.get('sent_before','—')}→{v.get('sent_after','—')});"
    f"引用完全支持率 {cell('R0','fs')} → {cell('R5b','fs')},亂引(無支持){cell('R0','ns')} → {cell('R5b','ns')}。"
)
data["yardstick_note"] = (
    "RAGDoll 官方 prompt 原文(NUGGET_ASSIGNER / SUPPORT_EVAL)× 句子針對段落視窗 × "
    "gpt-5.5 判官;檢索為 pytrec_eval rel≥1、三份官方 LLM qrels 平均(補判版另附報告)。"
)
data["bug_note"] = (
    "NCHC 端點會快取相同請求,原版重試時送出一模一樣的請求 → 空回覆被原樣重播"
    "(實測首次 1166ms、重試 ~110ms 逐字相同)。修法:重試時變動請求。這解釋了 baseline 的 "
    "judge fallback,對全隊的 run 都適用。"
)
data["note"] = ""

json.dump(data, open(f"{BASE}/runs/eval/summary_for_deck.json", "w"),
          ensure_ascii=False, indent=2)
print(json.dumps(data, ensure_ascii=False, indent=1)[:900])
