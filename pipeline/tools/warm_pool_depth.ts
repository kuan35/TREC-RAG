// 把候選池「深處」的全文一次抓齊，讓 CE 重排能做到 rank 1000。
//
//   npx tsx tools/warm_pool_depth.ts runs/ladder/VFs --depth 1000 --conc 8
//
// 跟 warm_doc_cache.ts 的差別
// --------------------------
// warm_doc_cache 讀的是 topics/*.fusion_scores.json，而那個檔**每題只有 100 筆**
// （三軌重排的 head-100 視窗），所以它結構上到不了 depth>100。這支改讀
// candidate_pool_top5000.trec，那裡每題有完整 5000 筆。
//
// 另一個差別是並行。warm_doc_cache 是單執行緒 + 120ms 節流，抓 22k 篇要 2.5 小時；
// 這支用 N 個 worker 共吃一個游標，實測 8 並行約 20 分鐘。
//
// 為什麼要抓這一段
// ----------------
// 相關文件的分佈（22 題、三份 qrels、rel>=2）：
//
//     rank 1–1000     27.9%   ← 現在拿得到分的
//     rank 1001–5000  19.1%   ← 撈到了，但官方每題上限 1000 篇，交不出去
//     從沒撈到        52.9%
//
// 池 R@1000 = 0.2937、R@5000 = 0.4895，而完美檢索在 depth 1000 的天花板是 0.9918。
// 也就是說把已經在手上的文件重排進前 1000 名，上限就有 +0.196 —— 一篇新的都不用撈。
// CE 現在只跑 head-100，那 900 個名次是靠 BM25 融合分數排的，沒有任何語意訊號。
//
// 這支只寫 .cache/docs，不動 run 產出、不碰提交檔。中斷可直接重跑（已快取的會跳過）。
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { readCache, writeCache } from "../src/trec-rag-2026/retrieval/doc_cache";

const BASE = process.env.PYSERINI_BASE_URL || "http://api.castorini.uwaterloo.ca";
const INDEX = process.env.PYSERINI_INDEX || "climbmix-400b";
const TOKEN = process.env.PYSERINI_API_TOKEN?.trim();

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function extractText(doc: any): string {
  if (typeof doc === "string") return doc;
  if (doc && typeof doc === "object") {
    for (const k of ["contents", "text", "body", "raw"]) if (typeof doc[k] === "string") return doc[k];
  }
  return "";
}

/** 跟 iterative_runner 同一套退避：max(伺服器建議, 指數成長) + 抖動（見 VERSIONS.md §5.1）。 */
function backoff(r: Response | null, attempt: number): number {
  const server = Number(r?.headers.get("retry-after")) * 1000 || 0;
  return Math.max(server, Math.min(30000, 500 * 2 ** attempt)) + Math.random() * 400;
}

async function fetchOne(docid: string): Promise<boolean> {
  const url = `${BASE.replace(/\/+$/, "")}/v1/${INDEX}/doc/${encodeURIComponent(docid)}`;
  for (let a = 1; a <= 8; a++) {
    let r: Response;
    try { r = await fetch(url, { headers: TOKEN ? { authorization: `Bearer ${TOKEN}` } : {} }); }
    catch { await sleep(backoff(null, a)); continue; }
    if (r.status === 404) { writeCache(INDEX, docid, { found: false, text: "" }); return true; }
    if (r.ok) {
      // body 讀取也可能被連線重置切斷 —— 一樣視為可重試
      try {
        writeCache(INDEX, docid, { found: true, text: extractText(((await r.json()) as any).doc) });
        return true;
      } catch { await sleep(backoff(null, a)); continue; }
    }
    if (![429, 500, 502, 503, 504].includes(r.status)) return false;
    await sleep(backoff(r, a));
  }
  return false;
}

async function main() {
  const runDir = process.argv[2];
  const depth = Number(process.argv[process.argv.indexOf("--depth") + 1]) || 1000;
  const conc = Number(process.argv[process.argv.indexOf("--conc") + 1]) || 8;
  if (!runDir) { console.error("用法: warm_pool_depth.ts <run 目錄> [--depth 1000] [--conc 8]"); process.exit(2); }

  // 候選池是 TREC 格式：qid Q0 docid rank score tag
  const byTopic = new Map<string, { rank: number; docid: string }[]>();
  for (const line of readFileSync(join(runDir, "candidate_pool_top5000.trec"), "utf8").split("\n")) {
    const f = line.split(/\s+/);
    if (f.length < 4) continue;
    if (!byTopic.has(f[0])) byTopic.set(f[0], []);
    byTopic.get(f[0])!.push({ rank: Number(f[3]), docid: f[2] });
  }
  const want = new Set<string>();
  for (const rows of byTopic.values()) {
    rows.sort((a, b) => a.rank - b.rank);
    for (const r of rows.slice(0, depth)) want.add(r.docid);
  }

  const todo = [...want].filter((d) => readCache(INDEX, d) === null);
  console.log(`${runDir}｜${byTopic.size} 題｜前 ${depth} 篇｜不重複 ${want.size} 篇，其中 ${todo.length} 篇還沒快取｜${conc} 並行`);
  if (!todo.length) { console.log("全部已快取，不用抓。"); return; }

  const t0 = Date.now();
  let cursor = 0, ok = 0, fail = 0, done = 0;
  await Promise.all(Array.from({ length: conc }, async () => {
    for (;;) {
      const i = cursor++;
      if (i >= todo.length) return;
      (await fetchOne(todo[i])) ? ok++ : fail++;
      // 節流分攤到各 worker：整體速率仍受 Pyserini 的每秒窗口限制，別把別人的額度吃光。
      await sleep(60);
      if (++done % 500 === 0) {
        const el = (Date.now() - t0) / 1000;
        const eta = (todo.length - done) / (done / el) / 60;
        console.log(`  ${done}/${todo.length}  成功 ${ok} 失敗 ${fail}  ${(done / el).toFixed(1)} 篇/秒  剩約 ${eta.toFixed(0)} 分`);
      }
    }
  }));
  console.log(`完成：成功 ${ok}　失敗 ${fail}　歷時 ${((Date.now() - t0) / 60000).toFixed(1)} 分（失敗的下次重跑會補）`);
}
main();
