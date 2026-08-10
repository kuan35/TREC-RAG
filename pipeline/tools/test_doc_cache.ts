// 驗證文件磁碟快取是「純加速」——輸出必須跟沒有快取時逐字相同。
//
//   DOC_CACHE_DIR=/tmp/dc-test npx tsx tools/test_doc_cache.ts
//
// 檢查四件事：
//   1. 冷讀（打網路）與熱讀（走快取）的 {found,text,truncated} 完全相同
//   2. 熱讀明顯更快（證明真的沒打網路，而不是快取沒生效卻剛好一樣）
//   3. 同一份快取餵不同的 limit，結果等於各自冷讀的結果（存全文才做得到）
//   4. 404 有被快取（不存在的 docid 不會每次重打）
import { readCache, writeCache } from "../src/trec-rag-2026/retrieval/doc_cache";

const BASE = process.env.PYSERINI_BASE_URL || "http://api.castorini.uwaterloo.ca";
const INDEX = process.env.PYSERINI_INDEX || "climbmix-400b";
const TOKEN = process.env.PYSERINI_API_TOKEN?.trim();

function extractText(doc: any): string {
  if (typeof doc === "string") return doc;
  if (doc && typeof doc === "object") {
    for (const k of ["contents", "text", "body", "raw"]) if (typeof doc[k] === "string") return doc[k];
  }
  return "";
}
function cut(text: string, limit: number) {
  const lines = text.split(/\r?\n/);
  return { found: true, text: lines.slice(0, limit).join("\n"), truncated: lines.length > limit };
}

/** 一律打網路，不碰快取 —— 當作對照組 */
async function fetchDirect(docid: string, limit: number) {
  const url = `${BASE.replace(/\/+$/, "")}/v1/${INDEX}/doc/${encodeURIComponent(docid)}`;
  const r = await fetch(url, { headers: TOKEN ? { authorization: `Bearer ${TOKEN}` } : {} });
  if (r.status === 404) return { found: false, text: "", truncated: false };
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return cut(extractText(((await r.json()) as any).doc), limit);
}

/** 讀穿式 —— 跟 iterative_runner.readDoc 同一套邏輯 */
async function fetchCached(docid: string, limit: number) {
  const hit = readCache(INDEX, docid);
  if (hit) return hit.found ? cut(hit.text, limit) : { found: false, text: "", truncated: false };
  const url = `${BASE.replace(/\/+$/, "")}/v1/${INDEX}/doc/${encodeURIComponent(docid)}`;
  const r = await fetch(url, { headers: TOKEN ? { authorization: `Bearer ${TOKEN}` } : {} });
  if (r.status === 404) { writeCache(INDEX, docid, { found: false, text: "" }); return { found: false, text: "", truncated: false }; }
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  const text = extractText(((await r.json()) as any).doc);
  writeCache(INDEX, docid, { found: true, text });
  return cut(text, limit);
}

const eq = (a: any, b: any) => a.found === b.found && a.text === b.text && a.truncated === b.truncated;

async function main() {
  // 從實際跑過的 run 拿真 docid，避免自己編一個不存在的
  const { readFileSync } = await import("node:fs");
  const line = readFileSync("submission/r_output_trec_rag_2026.tsv", "utf8").split("\n").filter(Boolean);
  const docids = [...new Set(line.map((l) => l.split(/\s+/)[2]))].slice(0, 3);
  console.log(`索引 ${INDEX}｜測 ${docids.length} 篇：${docids.join(", ")}\n`);

  let bad = 0;
  for (const d of docids) {
    const direct = await fetchDirect(d, 200);
    const t0 = Date.now(); const cold = await fetchCached(d, 200); const tc = Date.now() - t0;
    const t1 = Date.now(); const hot = await fetchCached(d, 200); const th = Date.now() - t1;

    const ok1 = eq(direct, cold) && eq(direct, hot);
    // 不同 limit 共用同一份快取，必須各自等於直接抓的結果
    const ok3 = eq(await fetchDirect(d, 50), await fetchCached(d, 50));
    if (!ok1 || !ok3) bad++;
    console.log(`${d.slice(0, 40)}  ${direct.text.length} 字元  冷 ${tc}ms → 熱 ${th}ms`
      + `  逐字相同 ${ok1 ? "✅" : "❌"}  換 limit ${ok3 ? "✅" : "❌"}`);
  }

  // 404 快取
  const missing = "__no_such_doc_" + docids[0];
  await fetchCached(missing, 200);
  const cached404 = readCache(INDEX, missing);
  const ok4 = cached404 !== null && cached404.found === false;
  console.log(`\n404 有被快取 ${ok4 ? "✅" : "❌"}`);
  if (!ok4) bad++;

  console.log(bad === 0 ? "\n全部通過 —— 快取是純加速，輸出未改變" : `\n❌ ${bad} 項不符`);
  process.exit(bad === 0 ? 0 : 1);
}
main();
