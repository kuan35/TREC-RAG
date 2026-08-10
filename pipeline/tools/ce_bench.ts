// 一次性量測：CrossEncoder 單執行緒吞吐（S1 尾段重選的成本上限依據）
import { rerankWithCrossEncoder } from "../src/trec-rag-2026/retrieval/cross_encoder_rerank";

async function main() {
  const text = "Carbon capture technology separates and stores carbon dioxide from industrial sources. ".repeat(60);
  const cands = Array.from({ length: 24 }, (_, i) => ({ docid: `d${i}`, text }));
  await rerankWithCrossEncoder("carbon capture", cands.slice(0, 2));
  const t0 = Date.now();
  await rerankWithCrossEncoder("carbon capture and storage policy", cands);
  const ms = Date.now() - t0;
  console.log(`24 pairs / ${ms} ms → ${(ms / 24).toFixed(1)} ms/pair, ${(1000 / (ms / 24)).toFixed(1)} pairs/s`);
  console.log(`dev22 S1（22 × 4800 = 105,600 pairs）≈ ${(105600 * (ms / 24) / 1000 / 60).toFixed(0)} 分鐘（單執行緒、未批次）`);
}
main();
