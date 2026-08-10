#!/usr/bin/env python3
"""把所有 summary.json 合併成一張統一口徑比較表。

來源有兩處，兩者都是同一套 ragdoll_evaluate.py harness 產生的：
  1. eval/results/            —— 本次重評的（各人的答案檔）
  2. kuan 的 runs/eval/       —— kuan 先前已用同一 harness + 同一判官評過的

用法:
  python3 eval/collect_table.py                     # 預設判官 nchc:gpt-oss-120b
  python3 eval/collect_table.py --judge all         # 列出所有判官，用來看判官差異
  python3 eval/collect_table.py --tsv out.tsv
"""
import argparse
import json
import os
import glob

HERE = os.path.dirname(os.path.abspath(__file__))


def _find_up(rel, start, levels=6):
    """eval/ 可能在 team-copies/ 或 team-copies/integrated-pipeline/ 底下，兩者都要能解析。"""
    d = start
    for _ in range(levels):
        cand = os.path.join(d, rel)
        if os.path.isdir(cand):
            return cand
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return None


KUAN_EVAL = _find_up(os.path.join("kuan", "kuan", "team-stack-w4", "runs", "eval"), HERE)

SOURCES = [
    (os.path.join(HERE, "results"), None),   # owner 由 manifest 決定
    (KUAN_EVAL, "kuan"),                     # kuan 先前用同一 harness + 同一判官評好的 15 份
]


def load_manifest_owners():
    owners, notes = {}, {}
    path = os.path.join(HERE, "manifest.tsv")
    if not os.path.exists(path):
        return owners, notes
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 3:
            owners[parts[0]] = parts[1]
            notes[parts[0]] = parts[3] if len(parts) > 3 else ""
    return owners, notes


def collect(judge_filter):
    owners, notes = load_manifest_owners()
    rows = []
    for src_dir, default_owner in SOURCES:
        if not src_dir or not os.path.isdir(src_dir):
            continue
        for path in sorted(glob.glob(os.path.join(src_dir, "*.summary.json"))):
            base = os.path.basename(path)[: -len(".summary.json")]
            # base = "<label>.<judgetag>"
            if "." not in base:
                continue
            label, jtag = base.rsplit(".", 1)
            # judgetag 形如 nchc-gpt-oss-120b / codex-gpt-5-5
            try:
                data = json.load(open(path, encoding="utf-8"))
            except Exception:
                continue
            judge = data.get("judge", jtag)
            if judge_filter and judge_filter != "all" and judge != judge_filter:
                continue
            cov = data.get("coverage") or {}
            sup = data.get("support") or {}
            rows.append({
                "label": label,
                "owner": owners.get(label, default_owner or "?"),
                "judge": judge,
                "n_topics": cov.get("n_topics"),
                "v_strict": cov.get("strict_vital_score"),
                "all": cov.get("all_score"),
                "fs": sup.get("FS_rate"),
                "ps": sup.get("PS_rate"),
                "ns": sup.get("NS_rate"),
                "note": notes.get(label, ""),
                "path": path,
            })
    return rows


def fmt(v, width, prec):
    if isinstance(v, (int, float)):
        return f"{v:{width}.{prec}f}"
    return f"{'-':>{width}}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge", default="nchc:gpt-oss-120b",
                    help="判官過濾；'all' 顯示全部")
    ap.add_argument("--tsv", default=None, help="另存 TSV")
    ap.add_argument("--sort", default="v_strict", choices=["v_strict", "label", "owner"])
    args = ap.parse_args()

    rows = collect(args.judge)
    if not rows:
        print("沒有找到任何 summary.json —— 重評可能還沒跑完")
        return

    if args.sort == "v_strict":
        rows.sort(key=lambda r: (r["v_strict"] is None, -(r["v_strict"] or 0)))
    else:
        rows.sort(key=lambda r: (r[args.sort] or "", r["label"]))

    show_judge = args.judge == "all"
    hdr = f"{'label':22s} {'owner':7s} "
    if show_judge:
        hdr += f"{'judge':20s} "
    hdr += f"{'題':>3s} {'V_strict':>9s} {'A':>7s} {'FS%':>6s} {'PS%':>6s} {'NS%':>6s}"
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        line = f"{r['label']:22s} {r['owner']:7s} "
        if show_judge:
            line += f"{r['judge']:20s} "
        line += (f"{str(r['n_topics'] or '-'):>3s} {fmt(r['v_strict'],9,4)} "
                 f"{fmt(r['all'],7,4)} {fmt(r['fs'],6,1)} {fmt(r['ps'],6,1)} {fmt(r['ns'],6,1)}")
        print(line)

    print(f"\n判官 = {args.judge}；V_strict = strict_vital_score（主指標）；"
          f"A = all_score；FS/PS/NS = 引用完全/部分/無支持率")
    print(f"共 {len(rows)} 筆。全部由 eval/ragdoll_evaluate.py 同一套 harness 產生。")

    if args.tsv:
        cols = ["label", "owner", "judge", "n_topics", "v_strict", "all", "fs", "ps", "ns", "note"]
        with open(args.tsv, "w", encoding="utf-8") as f:
            f.write("\t".join(cols) + "\n")
            for r in rows:
                f.write("\t".join("" if r[c] is None else str(r[c]) for c in cols) + "\n")
        print(f"TSV -> {args.tsv}")


if __name__ == "__main__":
    main()
