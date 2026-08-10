// 一次性探針：對第 1 題跑完整的 Core Facet 流程，印出每一步的結果。
import { readFileSync } from "node:fs";
import { createLlmClient } from "../src/llm/create";
import { normalizeLlmClientConfig } from "../src/llm/config";
import { parseTrecRag2026TopicsTsv } from "../src/trec-rag-2026/retrieval/topics";
import { generateFacetQueries } from "../src/trec-rag-2026/retrieval/facet_queries";

async function main() {
  for (const line of readFileSync(".env.local", "utf8").split("\n")) {
    const m = /^([A-Z_]+)=(.*)$/.exec(line.trim()); if (m) process.env[m[1]] = m[2];
  }
  const topics = parseTrecRag2026TopicsTsv(readFileSync("/tmp2/intern/wei/team-copies/kuan/TREC-RAG/data/topics/rag25-topics-dev.tsv", "utf8"));
  const llm = createLlmClient(normalizeLlmClientConfig(process.env.PROBE_MODEL ?? "gpt-oss-120b"), process.env);
  const t0 = Date.now();
  const fq = await generateFacetQueries(llm, topics[0].narrative);
  console.log(`topic ${topics[0].qid}｜${((Date.now() - t0) / 1000).toFixed(0)}s｜ok=${fq.ok}`);
  if (!fq.ok) { console.log("失敗原因:", fq.failureReasons); return; }
  console.log(`Core ${fq.cores?.length} 個｜background hints ${fq.backgroundHints?.length}｜repairs`, fq.repairs);
  console.log(`\n第一輪 initial queries（${fq.facets.length}）:`);
  fq.facets.forEach((q) => console.log("   " + q));
  console.log(`\n第二輪 blind 重寫（${fq.rewrites.length}）:`);
  fq.rewrites.forEach((q) => console.log("   " + q));
  const c = fq.cores?.[0];
  if (c) console.log("\n第一個 Core:", JSON.stringify(c, null, 2).slice(0, 400));
}
main();
