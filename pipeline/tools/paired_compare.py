#!/usr/bin/env python3
"""任兩版的逐題配對比較 —— 消掉題目難度的變異，比只看平均敏感得多。

為什麼需要
----------
同設定重跑 V2 兩次，22 題平均就差 0.0243，逐題差的標準差高達 0.1005
（單題最大差 0.2000）。用「獨立平均」判斷，兩版要差 0.043 以上才算數 ——
這個門檻大到把 V4 vs V3（+0.031）、V5 vs V4（−0.010）全部吞掉。

但那個門檻有一大半是**題目難度的變異**，不是版本的差異：topic 233 本來就好答
（0.70），topic 273 本來就難（0.30）。兩版跑的是同一批題，所以可以逐題相減把它消掉。

    獨立比較   看 mean(A) 與 mean(B) 的差，噪音含題目難度
    配對比較   看 mean(A_i − B_i)，題目難度在相減時抵銷

配對後的標準誤通常小很多，同一份資料就能分出原本分不出的差異。

輸出三個東西
------------
1. 配對差的平均與 95% 信賴區間（用 t 分布）
2. 逐題勝負與符號檢定的 p 值（不假設常態，比 t 檢定保守）
3. 明確的裁決：信賴區間有沒有跨過 0

⚠️ 22 題就是 22 題。配對比較提高的是敏感度，不會憑空變出統計檢定力，
   也不會讓「只贏 12–10」變成有意義的結論。

用法
    python3 tools/paired_compare.py V2 V4
    python3 tools/paired_compare.py V2 V4 --metric A
    python3 tools/paired_compare.py --all          # 兩兩比對總表
"""
import argparse
import glob
import json
import itertools
import math
import os
import re
import statistics


def load(version, metric="V_strict", judge_tag="nchc-gpt-oss-120b"):
    """讀逐題分數。

    優先讀 eval/results/<版本>.<判官>.coverage.jsonl —— 那是評分器寫的權威來源，
    每題一行、永遠完整。**不要只靠 .eval.log**：涵蓋是可續跑的，已經評完的題重跑時
    會被 skip、log 裡就不會再出現那些 `[coverage] [qid] V_strict=` 行，於是同一版
    重評一次之後配對比較就讀到 0 題。實際踩過。
    """
    # 別人用同一 harness、同一判官評好的結果也要能配對比較 —— 沒有這一段就只能比自己人，
    # 而跨人的比較才是「我們的方法到底有沒有比較好」的關鍵問題。
    cands = [f"eval/results/{version}.{judge_tag}.coverage.jsonl"]
    for up in ("..", "../..", "../../.."):
        cands.append(os.path.join(up, "kuan/kuan/team-stack-w4/runs/eval",
                                  f"{version}.{judge_tag}.coverage.jsonl"))
    cov = next((c for c in cands if os.path.exists(c)), cands[0])
    if os.path.exists(cov):
        key = "strict_vital_score" if metric == "V_strict" else "all_score"
        rows = {}
        for line in open(cov):
            r = json.loads(line)
            rows.setdefault(r["qid"], r["scores"][key])   # 有重複就取第一次，與稽核工具一致
        if rows:
            return rows

    # 後備：舊的 log 解析（給還沒有 coverage.jsonl 的版本用）
    for path in (f"runs/ladder/{version}.eval.log", f"runs/ladder/eval.log"):
        if not os.path.exists(path):
            continue
        text = open(path).read()
        # eval.log 是共用的，可能含多版；用 run 路徑把區段切出來
        if path.endswith("/eval.log"):
            marker = f"runs/ladder/{version}/rag_output"
            idx = text.find(marker)
            if idx < 0:
                continue
            nxt = text.find("run: ", idx + 1)
            text = text[idx: nxt if nxt > 0 else len(text)]
        rows = {m.group(1): (float(m.group(2)), float(m.group(3)))
                for m in re.finditer(r'\[coverage\] \[(\w+)\] V_strict=([0-9.]+) A=([0-9.]+)', text)}
        if rows:
            return {k: (v[0] if metric == "V_strict" else v[1]) for k, v in rows.items()}
    return {}


def sign_test_p(wins, losses):
    """雙尾符號檢定。平手不計入（標準做法）。"""
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def compare(a_name, b_name, metric="V_strict", quiet=False):
    a, b = load(a_name, metric), load(b_name, metric)
    ks = sorted(set(a) & set(b), key=lambda x: int(x) if x.isdigit() else 0)
    if len(ks) < 3:
        if not quiet:
            print(f"{a_name} vs {b_name}: 共同題目太少（{len(ks)}），跳過")
        return None

    d = [a[k] - b[k] for k in ks]
    n = len(d)
    mean_d = statistics.mean(d)
    sd = statistics.stdev(d) if n > 1 else 0.0
    se = sd / math.sqrt(n)
    # t 的 0.975 分位，22 題(df=21) ≈ 2.080；小樣本用查表值，超過就用常態近似
    tcrit = {5: 2.776, 10: 2.262, 15: 2.145, 20: 2.093, 21: 2.080, 22: 2.074}.get(n - 1, 1.96)
    lo, hi = mean_d - tcrit * se, mean_d + tcrit * se
    wins = sum(1 for x in d if x > 0)
    losses = sum(1 for x in d if x < 0)
    ties = n - wins - losses
    p = sign_test_p(wins, losses)
    sig = lo > 0 or hi < 0

    if not quiet:
        print(f"=== {a_name} vs {b_name}（{metric}，{n} 題配對）===")
        print(f"  平均      {a_name} {statistics.mean(a[k] for k in ks):.4f}   "
              f"{b_name} {statistics.mean(b[k] for k in ks):.4f}")
        print(f"  配對差    {mean_d:+.4f}   95% 信賴區間 [{lo:+.4f}, {hi:+.4f}]   標準誤 {se:.4f}")
        print(f"  逐題勝負  {a_name} 贏 {wins} ／ {b_name} 贏 {losses}"
              f"{f' ／ 平手 {ties}' if ties else ''}   符號檢定 p = {p:.3f}")
        print(f"  裁決      {'✅ 信賴區間不含 0，差異可信' if sig else '⚠️ 信賴區間跨過 0，分不出差異'}")
        if sig and p > 0.05:
            print("            （注意：t 檢定顯著但符號檢定不顯著 —— 可能是少數題的大差距撐起來的，"
                  "看下面逐題）")
        if not quiet and n <= 25:
            big = sorted(ks, key=lambda k: a[k] - b[k])
            print(f"  差最大的題：{', '.join(f'{k} {a[k]-b[k]:+.2f}' for k in big[-3:][::-1])}"
                  f"｜差最小：{', '.join(f'{k} {a[k]-b[k]:+.2f}' for k in big[:3])}")
        print()
    return {"a": a_name, "b": b_name, "n": n, "mean_d": mean_d, "lo": lo, "hi": hi,
            "wins": wins, "losses": losses, "p": p, "sig": sig}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("versions", nargs="*", help="兩個版本名，或留空搭配 --all")
    ap.add_argument("--metric", default="V_strict", choices=["V_strict", "A"])
    ap.add_argument("--all", action="store_true", help="對所有有評分紀錄的版本兩兩比對")
    a = ap.parse_args()

    if a.all:
        vs = sorted({os.path.basename(p).split(".eval.log")[0]
                     for p in glob.glob("runs/ladder/*.eval.log")} - {"eval"})
        vs = [v for v in vs if load(v, a.metric)]
        print(f"有逐題評分紀錄的版本：{', '.join(vs)}\n")
        rows = [r for x, y in itertools.combinations(vs, 2)
                if (r := compare(x, y, a.metric, quiet=True))]
        rows.sort(key=lambda r: -abs(r["mean_d"]))
        print(f"{'比較':<22}{'配對差':>9}{'95% 信賴區間':>22}{'勝負':>10}{'p':>8}  裁決")
        print("-" * 82)
        for r in rows:
            print(f"{r['a']+' vs '+r['b']:<22}{r['mean_d']:>+9.4f}"
                  f"{f'[{r[chr(108)+chr(111)]:+.3f}, {r[chr(104)+chr(105)]:+.3f}]':>22}"
                  f"{f'{r[chr(119)+chr(105)+chr(110)+chr(115)]}-{r[chr(108)+chr(111)+chr(115)+chr(115)+chr(101)+chr(115)]}':>10}"
                  f"{r['p']:>8.3f}  {'✅' if r['sig'] else '⚠️'}")
        print()
        print("✅ = 95% 信賴區間不含 0（配對後仍可信）｜⚠️ = 分不出差異")
        print("⚠️ 22 題的檢定力有限：配對比較提高敏感度，但不會憑空變出結論。")
        return

    if len(a.versions) != 2:
        ap.error("要給兩個版本名，或用 --all")
    compare(a.versions[0], a.versions[1], a.metric)


if __name__ == "__main__":
    main()
