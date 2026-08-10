// 預抓 DoE 會用到的文件，把磁碟快取一次暖滿。
//
//   npx tsx tools/warm_doc_cache.ts runs/ladder/VFs --depth 100
//
// 為什麼是這個範圍
// ----------------
// W5 的搜尋要動 max-documents-read（12 → 60 → 84）。這些 run 讀的是**融合後排名的前段**，
// 也就是同一份 head-N。所以只要把每題前 depth 篇抓齊，depth 以內的所有設定就再也不用打網路。
// depth=100 覆蓋到 max-documents-read=100，22 題約 2200 篇。
//
// 這支腳本只寫快取，不動任何 run 產出、不碰提交檔。中斷可直接重跑，已抓過的會跳過。
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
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
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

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
    if (r.ok) { writeCache(INDEX, docid, { found: true, text: extractText(((await r.json()) as any).doc) }); return true; }
    if (![429, 500, 502, 503, 504].includes(r.status)) return false;
    await sleep(backoff(r, a));
  }
  return false;
}

async function main() {
  const runDir = process.argv[2];
  const depth = Number(process.argv[process.argv.indexOf("--depth") + 1]) || 100;
  if (!runDir) { console.error("用法: warm_doc_cache.ts <run 目錄> [--depth 100]"); process.exit(2); }

  // 從該 run 每題的排名檔取前 depth 篇
  const tdir = join(runDir, "topics");
  const want = new Set<string>();
  for (const f of readdirSync(tdir).filter((x) => x.endsWith(".fusion_scores.json"))) {
    const docs = JSON.parse(readFileSync(join(tdir, f), "utf8")) as any[];
    for (const d of docs.slice(0, depth)) if (d?.docid) want.add(d.docid);
  }

  const todo = [...want].filter((d) => readCache(INDEX, d) === null);
  console.log(`${runDir}｜前 ${depth} 篇｜不重複 ${want.size} 篇，其中 ${todo.length} 篇還沒快取`);

  let ok = 0, fail = 0;
  for (let i = 0; i < todo.length; i++) {
    (await fetchOne(todo[i])) ? ok++ : fail++;
    await sleep(120);   // 跟 run 內同樣的節流，避免把限流額度吃光影響別人
    if ((i + 1) % 100 === 0) console.log(`  ${i + 1}/${todo.length}  成功 ${ok} 失敗 ${fail}`);
  }
  console.log(`完成：成功 ${ok}　失敗 ${fail}　（失敗的下次重跑會補）`);
}
main();
