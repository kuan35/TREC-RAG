// 檢查版本階梯的連貫性：逐版列出相對上一版改了什麼，並抓出矛盾設定。
// 不打任何 API。用法：npx tsx tools/chain_check.ts
import { BASE_POLICY } from "../src/trec-rag-2026/agentic-rag/iterative_runner";

const CHAIN = ["V0", "V1", "V2", "V3", "V4", "V5", "V6", "V7"];
const VARIANTS: Record<string, string> = { V1b: "V1", V2b: "V2", V4b: "V4", V4c: "V4", V4d: "V4", V5b: "V4", V6b: "V5", S1: "V4", S4: "V6b", VF: "V2", VFs: "VF", "V2-n": "V2", "V2-w": "V2", "V2-d": "V2", "V2-p": "V2", "V2-v": "V2", "V2-vs": "V2-v", "V2-r2": "V2", "V2-sol": "V2-v", "V2-ce": "V2", "V2-i": "V2", "V4d-p": "V4d", "V2-e": "V2" };

const P: Record<string, any> = {};
async function load() {
  for (const name of [...CHAIN, ...Object.keys(VARIANTS)])
    P[name] = { ...BASE_POLICY, ...(await import(`../versions/${name}`)).POLICY };
}

async function main() {
await load();
const diff = (a: any, b: any) =>
  Object.keys(b).filter((k) => k !== "retrieval_policy" && JSON.stringify(a[k]) !== JSON.stringify(b[k]))
    .map((k) => `${k}: ${JSON.stringify(a[k])} → ${JSON.stringify(b[k])}`);

console.log("=== 正線 ⊃ 鏈 ===");
for (let i = 0; i < CHAIN.length; i++) {
  const cur = CHAIN[i], prev = i === 0 ? null : CHAIN[i - 1];
  const d = prev ? diff(P[prev], P[cur]) : [];
  console.log(`\n${cur}${prev ? ` （相對 ${prev} 改 ${d.length} 項）` : "（基準）"}`);
  for (const line of d) console.log(`   ${line}`);
}

console.log("\n=== 變體與側翼（不在鏈上）===");
for (const [name, base] of Object.entries(VARIANTS)) {
  const d = diff(P[base], P[name]);
  console.log(`\n${name} = ${base} + ${d.length} 項`);
  for (const line of d) console.log(`   ${line}`);
}

console.log("\n=== 一致性檢查 ===");
const problems: string[] = [];
const warnings: string[] = [];   // 設定沒錯、但值得在跑之前想一下的
for (const [name, pol] of Object.entries(P)) {
  if (pol.ledger_v2 && pol.evidence_ledger) problems.push(`${name}: ledger_v2 與 evidence_ledger 同時開啟（runner 會拋錯）`);
  if (pol.enumerative_style && !pol.evidence_ledger && !pol.ledger_v2) problems.push(`${name}: enumerative_style 沒有 ledger 保護（runner 會拋錯）`);
  if (pol.tail_reselect && pol.tail_reselect_head_keep !== pol.splice_head_keep) problems.push(`${name}: tail_reselect_head_keep(${pol.tail_reselect_head_keep}) 與 splice_head_keep(${pol.splice_head_keep}) 不一致`);
  if (pol.fixed_topk_evidence > 0 && pol.find_in_document) problems.push(`${name}: fixed_topk_evidence 與 find_in_document 同時開啟`);
  if (pol.dense_writing && pol.per_aspect_generation) problems.push(`${name}: dense_writing 與 per_aspect_generation 同時開啟（⑧ 的兩個候選不疊加）`);
  // ledger_v2 是自己一條生成路徑（runner 的 ledger 區塊在 dense_writing 之前，不依賴它），
  // 所以不需要 dense_writing。但它和 dense_writing 一樣是「單次生成吃固定證據包」，
  // 會取代 per-aspect —— 而 per-aspect 在我們這條線上實測大勝（V2 0.4729 vs 密集寫作 0.2824）。
  // 這是風險提示不是設定錯誤：開 ledger_v2 就等於再賭一次同樣的結構。
  if (pol.ledger_v2 && pol.per_aspect_generation)
    warnings.push(`${name}: ledger_v2 會取代 per-aspect 生成（單次生成吃 ${pol.dense_evidence_docs} 篇固定證據包）。密集寫作走同樣的結構，實測輸 V2 0.19 —— 跑之前先想清楚要不要賭`);
  // dense_evidence_docs / dense_evidence_chars 只有 dense_writing 或 ledger_v2 會讀。
  if (!pol.dense_writing && !pol.ledger_v2 && (pol.dense_evidence_docs !== 12 || pol.dense_evidence_chars !== 2500))
    problems.push(`${name}: 調了 dense_evidence_docs/chars 但 dense_writing 與 ledger_v2 都關著 —— 這個設定不會生效`);
}
console.log(problems.length ? problems.map((p) => "  ⚠️ " + p).join("\n") : "  ✅ 沒有矛盾設定");
if (warnings.length) console.log("\n=== 風險提示（不是錯誤）===\n" + warnings.map((w) => "  ⓘ " + w).join("\n"));
}
main();
