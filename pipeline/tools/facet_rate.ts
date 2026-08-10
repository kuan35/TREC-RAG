// 診斷用：對全 22 題只跑 Core Facet 那一段，量成功率與失敗原因。
// 不做檢索、不做生成、不寫 runs/。用法：npx tsx tools/facet_rate.ts
import { readFileSync } from "node:fs";
import { createLlmClient } from "../src/llm/create";
import { normalizeLlmClientConfig } from "../src/llm/config";
import { parseTrecRag2026TopicsTsv } from "../src/trec-rag-2026/retrieval/topics";
import { generateFacetQueries } from "../src/trec-rag-2026/retrieval/facet_queries";

async function main() {
  for (const line of readFileSync(".env.local", "utf8").split("\n")) {
    const m = /^([A-Z_]+)=(.*)$/.exec(line.trim()); if (m) process.env[m[1]] = m[2];
  }
  const model = process.env.PROBE_MODEL ?? "gpt-oss-120b";
  const topics = parseTrecRag2026TopicsTsv(
    readFileSync("/tmp2/intern/wei/team-copies/kuan/TREC-RAG/data/topics/rag25-topics-dev.tsv", "utf8"));
  const llm = createLlmClient(normalizeLlmClientConfig(model), process.env);
  console.log(`查詢模型 = ${model}｜span autofix = ${process.env.SPAN_AUTOFIX === "1" ? "on" : "off"}｜${topics.length} 題\n`);
  const reasons: Record<string, number> = {};
  let ok = 0; const cores: number[] = []; let repaired = 0;
  for (const [i, t] of topics.entries()) {
    const t0 = Date.now();
    const fq = await generateFacetQueries(llm, t.narrative, { spanAutofix: process.env.SPAN_AUTOFIX === "1" });
    const secs = ((Date.now() - t0) / 1000).toFixed(0);
    if (fq.ok) {
      ok++; cores.push(fq.cores?.length ?? 0);
      if (fq.repairs?.decomposition) repaired++;
      console.log(`${i + 1}/${topics.length} ${t.topicId.padEnd(4)} ✅ Core ${fq.cores?.length}｜查詢 ${fq.facets.length}+${fq.rewrites.length}｜${secs}s${fq.repairs?.decomposition ? "｜repaired" : ""}`);
    } else {
      const r = (fq.failureReasons ?? ["unknown"])[0].replace(/: [A-Za-z0-9_]+$/, "");
      reasons[r] = (reasons[r] ?? 0) + 1;
      console.log(`${i + 1}/${topics.length} ${t.topicId.padEnd(4)} ❌ ${r}｜${secs}s`);
    }
  }
  console.log(`\n=== 成功 ${ok}/${topics.length}（${(100 * ok / topics.length).toFixed(0)}%）===`);
  if (cores.length) console.log(`Core 數: 平均 ${(cores.reduce((a, b) => a + b, 0) / cores.length).toFixed(1)}（${Math.min(...cores)}–${Math.max(...cores)}）｜用到 repair: ${repaired}/${ok}`);
  if (Object.keys(reasons).length) {
    console.log("失敗原因:");
    for (const [r, n] of Object.entries(reasons).sort((a, b) => b[1] - a[1])) console.log(`  ${n} 題  ${r}`);
  }
}
main();
