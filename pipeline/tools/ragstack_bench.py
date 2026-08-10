#!/usr/bin/env python3
"""用 RAG-Stack 自己的 optimizer 搜我們的 R 設定空間，並量它會不會過擬合。

跑法（需要 /tmp2/intern/wei/.venv-ragstack）
    /tmp2/intern/wei/.venv-ragstack/bin/python tools/ragstack_bench.py \
        runs/ladder/VFs --budget 50 --seeds 5

在驗什麼
--------
RAG-Stack（arXiv 2608.03487）主張：**在相同評估次數下**，
RAG-PE（多目標 BO，qNEHVI）找到的 Pareto 前緣比既有搜尋法大 52.5–153.2%。

他們的品質軸是「每個設定跑一次」量到的，論文沒有處理品質量測的噪音。
我們實測同設定重跑 V_strict 差 0.0224、28 個版本的全距只有 0.0323 ——
所以這支腳本把 22 題切半：**在搜尋組搜，在保留組回報**。

    搜尋組 hypervolume  = 論文的量法
    保留組 hypervolume  = 這個設定換一批題目還剩多少

兩者的落差就是過擬合。三個方法（qNEHVI / Sobol / 隨機）一起比，
如果**保留組上三者打平**，那就代表瓶頸在量測不在搜尋 —— 換再好的 optimizer 也沒用。

目標函式是離線的：head-100 的三軌名次已快取在 fusion_scores.json，
重算融合權重與切點不用重跑檢索、不打任何 API。
"""
import argparse, os, statistics, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from config_search import load_qrels, load_topics, build, evaluate, pareto, hypervolume

RAGSTACK = "/tmp/claude-1019/-tmp2-intern-wei-team-copies/bfd16915-b18c-4674-8b5a-b2ccd308161a/scratchpad/rag-stack"

# ⚠️ 全部用離散格點：AgentGuidedQNEHVI 的 acquisition 是離散區域搜尋，
#    不接受 RangeParameter。三種方法共用同一個空間，比較才公平。
#    空間大小 9³ × 9 × 6 × 4 × 4 ≈ 63 萬組。
_W = [0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0]
_T = [0.0, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6]
PARAMS = [
    ("w_bm25",  "float", _W),
    ("w_ce",    "float", _W),
    ("w_dense", "float", _W),
    ("rrf_k",   "int",   [10, 20, 30, 60, 90, 120]),
    ("thr",     "float", _T),
    ("min_k",   "int",   [4, 8, 10, 12]),
    ("max_k",   "int",   [30, 50, 70, 100]),
]


def ax_space():
    from ax.core.search_space import SearchSpace
    from ax.core.parameter import ChoiceParameter, ParameterType
    pt = {"float": ParameterType.FLOAT, "int": ParameterType.INT}
    ps = [ChoiceParameter(name=n, parameter_type=pt[k], values=list(v),
                          is_ordered=True, sort_values=True)
          for n, k, v in PARAMS]
    return SearchSpace(parameters=ps)


def make_objective(topics, qrels, qids, with_sub=False):
    """回傳 (nDCG@10, Recall)，或 with_sub=True 時額外回傳階段級 sub-metrics。

    sub-metrics 是 RAG-Stack 的 P1 貢獻所需 —— 他們用一個 LLM agent 讀這些階段級訊號
    來引導搜尋（見 optimizer/agent/llm_agent.py），純 BO 只讀 combined 純量。
    我們能離線算出的階段級訊號：

        short_k_rate   ⑦ 切點：k < 10 的題目比例。nDCG@10 需要前 10 名才吃得滿，
                          這個值一高就直接說明「問題出在切太少」，而不是排序不好。
        mean_k         ⑦ 每題交幾篇 —— Recall 的直接驅動因子。
        head_conf      ⑥ 重排：實際交出去的前 10 篇的 ce_calibrated 平均，
                          代表重排對這一題有沒有鑑別力（ce_dead 的題目會很低）。
    """
    def f(c):
        ranked, ks, confs, short = {}, [], [], 0
        for q in qids:
            docs = topics[q]
            r = build(docs, float(c["w_bm25"]), float(c["w_ce"]), float(c["w_dense"]),
                      int(c["rrf_k"]), float(c["thr"]), int(c["min_k"]), int(c["max_k"]))
            ranked[q] = r
            ks.append(len(r))
            if len(r) < 10:
                short += 1
            byid = {d["docid"]: (d.get("ce_calibrated") or 0.0) for d in docs}
            head = [byid.get(d, 0.0) for d in r[:10]]
            if head:
                confs.append(sum(head) / len(head))
        nd, rc, _ = evaluate(ranked, qrels, qids)
        if not with_sub:
            return nd, rc
        sub = {
            "short_k_rate": short / max(len(qids), 1),
            "mean_k": statistics.mean(ks) if ks else 0.0,
            "head_conf": statistics.mean(confs) if confs else 0.0,
        }
        return nd, rc, sub
    return f


def run_optimizer(kind, budget, seed, space, fit_f):
    """回傳評估過的 [(nDCG, Recall, config)]。"""
    if kind == "random":
        import random
        rng = random.Random(seed)
        out = []
        for _ in range(budget):
            c = {}
            for name, k, vals in PARAMS:
                c[name] = rng.choice(vals)   # 與 Ax 共用同一組格點
            nd, rc = fit_f(c)
            out.append((nd, rc, c))
        return out

    sys.path.insert(0, RAGSTACK)
    use_sub = (kind == "agent")
    # ⚠️ agent 版把目標名稱寫死成 performance / quality（他們的語意是「吞吐量 vs 答案品質」）。
    #    我們兩軸都是品質，所以做名稱對應：quality→nDCG@10、performance→Recall。
    #    純粹是為了餵進他們的程式，語意上 performance 這裡**不是**吞吐量。
    NAME_Q, NAME_P = ("quality", "performance") if use_sub else ("ndcg10", "recall")
    ndcg_obj = {"objective_name": NAME_Q, "cost": 1.0, "ref_point": 0.0}
    if use_sub:
        # RAG-Stack 的 P1：把品質目標拆成階段級分量，讓 agent 知道該往哪個方向探
        ndcg_obj["sub_metrics"] = [
            {"name": "short_k_rate", "description": "交不滿 10 篇的題目比例（切點太保守會直接壓低 nDCG@10）"},
            {"name": "mean_k",       "description": "每題實際交出的篇數"},
            {"name": "head_conf",    "description": "交出去的前 10 篇的 CE 信心平均（重排有沒有鑑別力）"},
        ]
    objectives = [ndcg_obj, {"objective_name": NAME_P, "cost": 1.0, "ref_point": 0.0}]

    if kind == "sobol":
        from rag_stack.optimizer.sobol import Sobol
        opt = Sobol(config_space=space, objectives=objectives, seed=seed)
    elif kind == "agent":
        from rag_stack.optimizer.botorch.greedy_then_hv_anchor_agent_qnehvi import AnchorAgentQNEHVI
        # ⚠️ llm_agent.py 把 client 寫死成 f"openai/deepseek/{model}" —— 不管模型叫什麼都走
        #    DeepSeek 那條路。所以要讓它用我們的免費端點，得設 DEEPSEEK_BASE_URL / DEEPSEEK_API_KEY
        #    （他們的 deepseek client 本來就只是 OpenAI 相容 client）。
        #    沒設的話失敗是**靜默的**：log 只寫 "skipping agent this iter"，
        #    流程照跑完並回報 HV —— 會拿到一組看起來正常但 agent 從未參與的數字。
        opt = AnchorAgentQNEHVI(config_space=space, objectives=objectives, seed=seed,
                                agent_model=os.environ.get("JUDGE_MODEL", "gpt-oss-120b"))
    else:
        from rag_stack.optimizer.botorch.ax_qnehvi import AxQNEHVI
        opt = AxQNEHVI(config_space=space, objectives=objectives, seed=seed, use_gpu=False)

    out = []
    while len(out) < budget:
        sug, _ = opt.suggest(1)
        if not sug:
            break
        for c in sug:
            # ⚠️ add_objectives 必須收到 suggest() 回傳的**同一個 dict 物件**
            #    （它用 id() 比對 pending list），所以只能另外做一份攤平的視圖來評估。
            flat = dict(c)
            for v in list(c.values()):
                if isinstance(v, dict):
                    flat.update(v)
            res = fit_f(flat)
            nd, rc = res[0], res[1]
            out.append((nd, rc, flat))
            # 有 sub_metrics 的目標要傳 {"combined": 純量, "<子指標>": 值}（見 optimizer/base.py）
            nd_val = {"combined": nd, **res[2]} if use_sub else nd
            opt.add_objectives([c], {NAME_Q: [nd_val], NAME_P: [rc]})
        if len(out) >= budget:
            break
    return out[:budget]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--qrels", default="../kuan/TREC-RAG/data/qrels")
    ap.add_argument("--budget", type=int, default=50)
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--methods", default="qnehvi,sobol,random")
    a = ap.parse_args()

    qrels = load_qrels(a.qrels)
    topics = load_topics(a.run_dir)
    qids = sorted(topics)
    space = ax_space()

    print(f"版本 {os.path.basename(a.run_dir.rstrip('/'))}｜{len(qids)} 題｜預算 {a.budget}｜{a.seeds} seeds")
    print(f"目標 nDCG@10 × Recall（rel>=2，三份 qrels 平均）\n")

    rows = {}
    for method in a.methods.split(","):
        fit_hv, held_hv = [], []
        for seed in range(a.seeds):
            sh = qids[:]
            import random as _r
            _r.Random(seed).shuffle(sh)
            h = len(sh) // 2
            fit, held = sorted(sh[:h]), sorted(sh[h:])
            fit_f  = make_objective(topics, qrels, fit, with_sub=(method == 'agent'))
            held_f = make_objective(topics, qrels, held)

            evals = run_optimizer(method, a.budget, seed, space, fit_f)
            if not evals:
                continue
            front = pareto(evals)
            fit_hv.append(hypervolume(front))
            # 把搜尋組的前緣設定拿到保留組上重評，再算 hypervolume
            transferred = [(*held_f(c)[:2], c) for _, _, c in front]
            held_hv.append(hypervolume(pareto(transferred)))
            print(f"  {method:<8} seed {seed}  搜尋組 HV {fit_hv[-1]:.5f}  保留組 HV {held_hv[-1]:.5f}")
        if fit_hv:
            rows[method] = (statistics.mean(fit_hv), statistics.mean(held_hv),
                            statistics.pstdev(held_hv))

    print(f"\n{'方法':<10}{'搜尋組 HV':>12}{'保留組 HV':>12}{'保留組 SD':>12}")
    print("─" * 46)
    for m, (f, h, sd) in sorted(rows.items(), key=lambda kv: -kv[1][1]):
        print(f"{m:<10}{f:>12.5f}{h:>12.5f}{sd:>12.5f}")
    if len(rows) > 1:
        best = max(rows.values(), key=lambda v: v[1])[1]
        worst = min(rows.values(), key=lambda v: v[1])[1]
        sd = statistics.mean(v[2] for v in rows.values())
        print(f"\n保留組上最好與最差的差距 {best - worst:+.5f}　seed 間標準差 {sd:.5f}")
        print("  差距小於標準差 → 三種方法在保留組上分不出高下，瓶頸在量測不在搜尋")


if __name__ == "__main__":
    main()
