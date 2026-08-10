#!/usr/bin/env python3
"""生成官方 119 題的面向檢查表，並轉成 .w5fork 的 items 格式。

    cd /tmp2/intern/kuan/TREC-RAG && \
    .venv/bin/python3 /tmp2/intern/wei/team-copies/integrated-pipeline/tools/gen_official_checklists.py

兩步：
  1. 用 kuan 的 src/checklist.py 從 narrative 生成（nuggets 格式、可續跑），
     方法與 dev22 的 generated-dev.jsonl 完全相同 —— 不是新方法，是同一支程式換題目。
  2. 轉成 .w5fork/checklist-official119.jsonl 的 {"qid","items":[...]} 格式：
     items = 各 sub-narrative（去引號），任一 nugget 為 vital 就加 " (vital)" 後綴。
     轉法是從 checklist-dev22.jsonl 與 generated-dev.jsonl 的對應關係反推並驗證的。
"""
import json
import os
import sys

KUAN = "/tmp2/intern/kuan/TREC-RAG"
PIPE = "/tmp2/intern/wei/team-copies/integrated-pipeline"
TOPICS = f"{KUAN}/data/topics/trec_rag_2026_queries.tsv"
RAW_OUT = f"{KUAN}/data/checklists/generated-official119.jsonl"
ITEMS_OUT = f"{PIPE}/.w5fork/checklist-official119.jsonl"

sys.path.insert(0, KUAN)
os.chdir(KUAN)

from src.checklist import generate_checklists_file          # noqa: E402
from src.common import load_nchc_key                        # noqa: E402
from src.rag_tools import NCHCClient                        # noqa: E402


def to_items(record):
    order, vitals = [], set()
    for n in record["nuggets"]:
        sub = n["mapped_sub_narrative"].strip().strip('"')
        if sub not in order:
            order.append(sub)
        if n["importance"] == "vital":
            vitals.add(sub)
    return {"qid": record["qid"],
            "items": [s + (" (vital)" if s in vitals else "") for s in order]}


def selfcheck():
    """轉換規則先在 dev22 上驗：轉 generated-dev 應重現 checklist-dev22。"""
    have = {}
    for line in open(f"{PIPE}/.w5fork/checklist-dev22.jsonl", encoding="utf-8"):
        if line.strip():
            d = json.loads(line)
            have[d["qid"]] = d["items"]
    hits = tot = 0
    for line in open(f"{KUAN}/data/checklists/generated-dev.jsonl", encoding="utf-8"):
        if not line.strip():
            continue
        r = to_items(json.loads(line))
        if r["qid"] in have:
            tot += 1
            hits += r["items"] == have[r["qid"]]
    print(f"轉換規則自檢：dev22 重現 {hits}/{tot}")
    if tot and hits < tot:
        print("⚠️ 有不一致 —— 先檢查轉換規則再繼續。第一個不一致：")
        for line in open(f"{KUAN}/data/checklists/generated-dev.jsonl", encoding="utf-8"):
            r = to_items(json.loads(line))
            if r["qid"] in have and r["items"] != have[r["qid"]]:
                print(" 轉出:", r["items"][:3])
                print(" 現有:", have[r["qid"]][:3])
                break
        sys.exit(1)


def main():
    selfcheck()

    topics = []
    for line in open(TOPICS, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line.strip():
            continue
        qid, narrative = line.split("\t", 1)
        topics.append((qid, narrative))
    print(f"{len(topics)} 題官方題目")

    client = NCHCClient(load_nchc_key())
    generate_checklists_file(topics, RAW_OUT, client, "gpt-oss-120b")

    with open(ITEMS_OUT, "w", encoding="utf-8") as out:
        n = 0
        for line in open(RAW_OUT, encoding="utf-8"):
            if line.strip():
                out.write(json.dumps(to_items(json.loads(line)), ensure_ascii=False) + "\n")
                n += 1
    print(f"寫出 {ITEMS_OUT}（{n} 題）")


if __name__ == "__main__":
    main()
