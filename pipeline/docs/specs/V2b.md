# V2b（A/B 變體）— 原子句：一句一事實、一句一來源

**目標**：修掉 V2 的 FS 18.4%，而且不靠犧牲涵蓋率。

檢索、證據、預算分配全部與 V2 相同。**只改一件事：句子的粒度。**

程式：`versions/V2b.ts`｜階段：⑧ 寫作｜候選清單：[BAKEOFF.md](../BAKEOFF.md) 階段 ⑧

---

## 為什麼

V2 是本線涵蓋率最高的一版（V_strict **0.4729**），但引用是全表最差之一（FS **18.4%**、NS **25.9%**）。
拆開看原因很機械：

| | 句數 | 詞數 | 每句詞 | **每句引用數** | V_strict | FS |
|---|---:|---:|---:|---:|---:|---:|
| V2 | 30 | 994 | 33.2 | **1.7** | **0.4729** | 18.4% |
| 密集寫作（V3 舊版） | 44 | 682 | 15.7 | **1.0** | 0.2825 | **71.5%** |

**一句話混了兩篇文件的內容，判官逐句檢查時沒有任何一篇能單獨支持它 → 判 partial。**
這不是模型寫得爛，是 prompt 刻意調成這樣的。現行 `buildAspectAnswerPrompt` 明寫：

```
"Write DENSE, ENUMERATIVE sentences that state several related claims at once.
 25-40 words per sentence is normal and good here."
"Each sentence may cite at most three references."
"breadth of named dimensions matters far more than statistics"
```

那是往涵蓋率調的設計，而且有效 —— 但它同時決定了 FS 的上限。

---

## 改動

**`prompts.ts`**：`buildAspectAnswerPrompt` 新增 `atomic` 分支（旗標控制，預設走原本的列舉式）。

| | 正線（列舉式） | V2b（原子句） |
|---|---|---|
| 每句字數 | 25–40 詞 | **≤18 詞** |
| 每句引用 | 最多 3 篇 | **剛好 1 篇** |
| 每面向句數 | 2–5 | **6** |
| 廣度來自 | 句子長度（一句列舉整組） | **句子數量** |

關鍵的一條是把評分規則直接告訴模型：

> Each sentence must be fully supported by a **SINGLE** document on its own,
> because it will be checked against exactly one cited source.

**POLICY**：

```ts
atomic_sentences: true,
atomic_max_words: 18,
atomic_per_aspect_sentences: 6,   // 8–12 面向 × 6 ≈ 55–65 句（現行 30 句）
revise_max_tokens: 16384,         // 見下
```

`atomic_sentences` 與 `enumerative_style`（側翼 S4）**互斥**，runner 開頭有 assertion ——
兩者是 ⑧ 的相反候選（一個要更短，一個要更長）。

順帶把 `revise_max_tokens` 從 BASE 的 3000 調上來：V2 因為這個值而 22/22 靜默失敗
（grounded revision 要求禁刪句、每句都要重吐一次），本版句子更多（~60 句），
不修的話同樣的坑會踩得更重。

---

## ⚠️ 這不是穩贏的改動

團隊在另一條線上量過同一個取捨（[PIPELINE_INVENTORY](../PIPELINE_INVENTORY.md) §2-B，wei 的 B 系列）：

| | 句型 | 涵蓋(嚴) | hard 支持 |
|---|---|---:|---:|
| B2 | 完整度優先 15–25 字（**≈ V2b**） | 25.6% | **89.5%** |
| B3 | 列舉式 25–40 字（**≈ 現行 V2**） | **32.5%** | 56.3% |

**既有證據預測涵蓋會掉、支持會升** —— 跟「拆短是雙贏」的直覺相反。

仍然要跑，三個理由：

1. 那是 wei 自己的判官量的，**跨線數字不可直接比**（同一份答案換判官差 3pp、換分數定義差 8.6pp）
2. 起點不同 —— 我們的 V2 是 0.4729，B3 是 32.5%（不同口徑）
3. **真正沒人測過的是組合**：V3 的 `verify_revise` 疊在原子句上會不會就不必砍字數。
   V3 實測 verify_revise 把答案從 994 詞削到 792 詞（−20%），削掉的正是具體數字與實體清單
   —— 因為 V2 的長句本來就不適合逐句歸因，驗證層只能砍內容。
   句子若本來就是一句一來源，理論上驗證不需要砍就能通過。第 3 點才是本版的主要價值。

---

## 模型

全部 `gpt-oss-120b`，與 V2 相同。**刻意不用 Sol**：

1. per-aspect 生成收的是 **base** client（`generatePerAspectAnswer(…llm:a.llm…)`），
   writer client 只做 revision 與 verify_revise —— **Sol 根本碰不到本版改的東西**
2. 要跟 V2 的 0.4729 做乾淨對照，同時換句型又換模型會讓增益無法歸因

附帶好處：不需要訂閱額度，隨時可跑。

---

## 執行

```bash
RUN_ID=V2b OUTPUT_DIR=$PWD/runs/ladder/V2b bash scripts/run_ladder_par.sh V2b 2
bash scripts/eval_ladder.sh V2b
```

---

## 驗收條件

**主要**
1. **V_strict ≥ 0.4729**（守住 V2）
2. **FS 顯著高於 18.4%**

**次要（先看這些才知道 prompt 有沒有生效）**

3. 句數中位 **≥ 50**（現行 30）
4. 每句引用數中位 **= 1.0**（現行 1.7）
5. 總字數仍在 **900–1010**

句數沒上去就是 prompt 沒被遵守，**不是方法沒用** —— 先查再下結論。

```bash
python3 -c "
import json,statistics
rows=[json.loads(l) for l in open('runs/ladder/V2b/rag_output_trec_rag_2026.jsonl')]
sc=[len(d['answer']) for d in rows]
wd=[sum(len(s['text'].split()) for s in d['answer']) for d in rows]
cp=[statistics.mean(len(s.get('citations') or []) for s in d['answer']) for d in rows]
print(f'句數中位 {statistics.median(sc):.0f}｜詞數中位 {statistics.median(wd):.0f}｜每句引用數中位 {statistics.median(cp):.1f}')"
```

**退回條件**：V_strict 掉超過 3pp **且** FS 沒有明顯改善 → 原子句在本線無效，停在 V2。

---

## 贏了之後怎麼接

改 `versions/V3.ts` 的一行：

```ts
import { POLICY as V2 } from "./V2";    // →  from "./V2b"
```

V4–V7 因為都是 `...上一版` 繼承會自動跟著走，**不需要重編號、不動任何文件結構**。

---

## 產出

- `runs/ladder/V2b/`
- `eval/results/V2b.nchc-gpt-oss-120b.summary.json`
- `runs/ladder/V2b/VERDICT.md` —— 一句話結論 + 四個數字，**外加句數/每句引用數的實際值**
  （這一版的驗收有一半在句型統計上，沒記就無法判斷失敗是方法問題還是 prompt 沒生效）
