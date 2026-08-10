#!/usr/bin/env python3
"""煙霧測試的最終裁決：3 題的判官分數逐題對 W5c-pilot。

放行標準（訂在跑之前，不是看到數字再挑）：
  1. 3 題 V_strict 平均差 ≥ −0.019（判官噪音；API 高於 pilot 不扣分）
  2. 3 題合併 FS ≥ 90%
兩條都過 → 119 題走 API。
"""
import json
import os

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
QIDS = {"224", "407", "499"}
NOISE = 0.019


def load_cov(path):
    out = {}
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        d = json.loads(line)
        q = str(d.get("qid") or d.get("topic_id") or d.get("narrative_id"))
        if q in QIDS:
            out[q] = d
    return out


def vstrict(d):
    return d["scores"]["strict_vital_score"]


def support_counts(path):
    fs = ps = ns = 0
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        d = json.loads(line)
        if str(d.get("narrative_id") or d.get("qid")) not in QIDS:
            continue
        v = str(d.get("label") or "").upper()
        fs += v == "FS"
        ps += v == "PS"
        ns += v == "NS"
    return fs, ps, ns


def main():
    pilot = load_cov(os.path.join(ROOT, "eval", "results",
                                  "W5c-pilot.nchc-gpt-oss-120b.coverage.jsonl"))
    api = load_cov(os.path.join(ROOT, "runs", "eval",
                                "W5c-apismoke.nchc-gpt-oss-120b.coverage.jsonl"))

    print(f"{'題':>4} {'pilot V_strict':>14} {'API V_strict':>13} {'差':>8}")
    diffs = []
    for q in sorted(QIDS):
        a, b = vstrict(pilot[q]), vstrict(api[q])
        diffs.append(b - a)
        print(f"{q:>4} {a:>14.4f} {b:>13.4f} {b - a:>+8.4f}")
    mean = sum(diffs) / len(diffs)
    print(f"{'平均':>4} {'':>14} {'':>13} {mean:>+8.4f}   （噪音 ±{NOISE}）")

    fs, ps, ns = support_counts(os.path.join(
        ROOT, "runs", "eval", "W5c-apismoke.nchc-gpt-oss-120b.support.jsonl"))
    tot = fs + ps + ns
    fs_rate = fs / tot * 100 if tot else 0.0
    print(f"\nAPI 引用支持：FS {fs} / PS {ps} / NS {ns} → FS {fs_rate:.1f}%")

    ok_cov = mean >= -NOISE
    ok_fs = fs_rate >= 90
    print(f"\n涵蓋：{'過' if ok_cov else '不過'}（平均差 {mean:+.4f}，門檻 ≥ −{NOISE}）")
    print(f"引用：{'過' if ok_fs else '不過'}（FS {fs_rate:.1f}%，門檻 ≥ 90%）")
    print("\n→ " + ("放行：119 題走 API。" if ok_cov and ok_fs
                    else "不放行：看哪條沒過決定 —— 涵蓋掉太多就別用 API 寫作；只有 FS 低就查 support 明細。"))


if __name__ == "__main__":
    main()
