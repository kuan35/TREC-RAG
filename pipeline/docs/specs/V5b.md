# V5b — 固定 Top-20 證據（A/B 變體，⑦ 讀證據）

**基準**：V4｜**這不是階梯的一階**，是 ⑦ 的另一種做法。

---

## 與 V5 的差別：證據從哪裡來

| | 證據來源 |
|---|---|
| V5 | agentic 迴圈**剛好讀到**的文件，再在每篇「內部」定位相關段落 |
| **V5b** | **最終排序的前 20 篇**，不管迴圈讀過什麼 |

```ts
fixed_topk_evidence: 20,
dense_evidence_docs: 20,
find_in_document: false,    // 這一版要單獨量「固定 Top-20」本身
adaptive_budget: false,
```

實作在 runner：splice 之後、`answer()` 之前，清掉 `readDocs` 改讀排序前 20 篇。

---

## 設計理由

讓**證據品質與排序品質直接掛鉤**。
迴圈「剛好讀到」的文件不一定是排序認為最好的；固定取 Top-20 就把
「檢索做得好」直接傳導到「生成看到的東西」。

**受控實測**（同 generator / prompt / temperature / 深度 / schema / evaluator，只換證據來源）：

| 指標 | Δ |
|---|---:|
| Citation Support | **+0.189** |
| Unsupported | **−0.196** |
| Weighted Coverage | +0.049 |
| Strict Coverage | +0.043 |

而且只把 BM25 Top-20 換成 CE 重排後的 Top-20，四個指標也全升 ——
**這是全隊唯一一組「檢索改善傳導到生成」的受控證據**，也是整個階梯把 ④ 排在前面的依據。

---

## ⚠️ 已知的失敗邊界

更激進的版本已經被實測否決：**Adaptive Facet-Aware**（壓縮到 8 篇）
引用 +0.090 但涵蓋 **−0.030**，判定 **PASS but NOT SELECTED**。

歸因分析很清楚：有用 Top-100 替換的題組只掉 −0.0009 weighted，
**純壓縮到 8 篇的題組掉 −0.0536** —— **問題是壓縮太多，不是換更深的文件**。
所以 20 篇是下限，不要再往下壓。

---

## 執行與驗收

```bash
bash scripts/run_ladder.sh V5b
```

1. 每題的證據數 = 20（`final_read_docs_trace.json` 的 `documents_read_successful`）
2. 證據 docid 應該等於 `candidate_pool` 的前 20 名
3. 與 V5 比 V_strict 與 FS

**三種組合都可以試**：
- V5（篇內定位）
- V5b（固定 Top-20）
- **兩個都開**（Top-20 選文件 + find_in_document 選段落）—— 把 `find_in_document: true` 加回 V5b 即可
