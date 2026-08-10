// 召回天花板 vs 查詢數 —— 學長 2025 報告 Q2E 那一半的可行性測量。
//
//   npx tsx tools/query_expansion_probe.ts runs/ladder/VFs --extra 6
//
// 在測什麼
// --------
// 學長 2025 報告的 Stage 1 是「BM25 ⊕ dense 每子查詢 top-500 × 10 條」RRF 融成池，
// 內部對照顯示只用 BM25 的 R@5000 0.6554 → 加 dense 融合 0.7555。
// 我們的 Pyserini 只有 /search 與 /doc 兩條路由（伺服器自己回的錯誤訊息證實），
// 沒有 dense 端點、也拿不到語料自建索引，所以**撈回 BM25 沒撈到的文件**這半做不到。
//
// 但另一半做得到：他們用 10 條子查詢、我們只用 5.7 條。
// 這支腳本量的是**召回隨查詢數的邊際效益**：
//
//     只用 anchor → +query2doc → +facet 1 → … → +新增的 K 條
//
// 每一步報兩個數，兩個都要看
// --------------------------
//   聯集召回      候選宇宙的天花板。加查詢一定只增不減，所以它本身**不能**當
//                 「值不值得」的判準 —— 它會給出過度樂觀的答案。
//   RRF R@1000    融合後前 1000 名的召回。官方只讓我們每題交 1000 篇，
//                 所以這才是真正拿得到分的量。一篇新撈到的相關文件若落在
//                 rank 3000，對 R@1000 的貢獻是零。
//
// 判準：**R@1000 那一欄的邊際**。飽和 = 擴查詢沒用；還在長 = 划算。
// 兩欄背離（聯集漲、R@1000 不動）= 撈得到但排不上來，該修的是排序不是覆蓋。
//
// 只打 BM25，不動提交檔、不吃 Sol 額度。新查詢用免費的 gpt-oss-120b 生。
// 排名清單會存到 runs/ladder/qexp_lists.json，重算融合不必再打 API。
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { createLlmClient, generateJsonWithRetry } from "../src/llm/create";
import { normalizeLlmClientConfig } from "../src/llm/config";

const RUN = process.argv[2] || "runs/ladder/VFs";
const EXTRA = Number(process.argv[process.argv.indexOf("--extra") + 1]) || 6;
const BASE = process.env.PYSERINI_BASE_URL || "http://api.castorini.uwaterloo.ca";
const INDEX = process.env.PYSERINI_INDEX || "climbmix-400b";
const TOKEN = process.env.PYSERINI_API_TOKEN?.trim();
const DEPTH = 5000;

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function search(q: string): Promise<string[]> {
  const url = `${BASE.replace(/\/+$/, "")}/v1/${INDEX}/search?${new URLSearchParams({ query: q, hits: String(DEPTH) })}`;
  for (let a = 1; a <= 8; a++) {
    let r: Response;
    try { r = await fetch(url, { headers: TOKEN ? { authorization: `Bearer ${TOKEN}` } : {} }); }
    catch { await sleep(Math.min(30000, 500 * 2 ** a) + Math.random() * 400); continue; }
    if (r.ok) return ((await r.json()) as any).candidates?.map((c: any) => c.docid) ?? [];
    if (![429, 500, 502, 503, 504].includes(r.status)) return [];
    const server = Number(r.headers.get("retry-after")) * 1000 || 0;
    await sleep(Math.max(server, Math.min(30000, 500 * 2 ** a)) + Math.random() * 400);
  }
  return [];
}

/** 三份 qrels 各算一次再平均；rel>=2 才算相關。 */
function loadQrels() {
  const dir = "/tmp2/intern/kuan/TREC-RAG/data/qrels";
  const out: Record<string, Record<string, Set<string>>> = {};
  for (const f of readdirSync(dir)) {
    if (!f.endsWith(".qrels") || f.includes("additions")) continue;
    const m: Record<string, Set<string>> = {};
    for (const l of readFileSync(`${dir}/${f}`, "utf8").split("\n")) {
      const x = l.split(/\s+/);
      if (x.length === 4 && Number(x[3]) >= 2) (m[x[0]] ??= new Set()).add(x[2]);
    }
    out[f] = m;
  }
  return out;
}

async function main() {
  const Q = loadQrels();
  const traces = readFileSync(`${RUN}/retrieval_trace.jsonl`, "utf8").trim().split("\n").map((l) => JSON.parse(l));
  const llm = createLlmClient(normalizeLlmClientConfig({
    provider: "nchc_llm", model: "gpt-oss-120b", apiKeyEnv: "NCHC_API_KEY",
    baseUrl: process.env.NCHC_BASE_URL || "https://portal.genai.nchc.org.tw/api/v1",
    temperature: 0, maxTokens: 2048,
  } as any), process.env);

  // qid -> 每條查詢的排名清單（保留名次，融合才算得出來）
  const stages: string[] = [];
  const lists: Record<string, string[][]> = {};
  const wts: Record<string, number[]> = {};

  for (const t of traces) {
    const qid = String(t.topic_id);
    const queries: string[] = [t.anchor_query, ...(t.followup_queries ?? [])];

    // 再生 EXTRA 條新的、與既有查詢不重疊的子查詢
    let extra: string[] = [];
    try {
      const p = `Topic narrative:\n${t.anchor_query}\n\nExisting search queries:\n`
        + queries.slice(1).map((q, i) => `${i + 1}. ${q}`).join("\n")
        + `\n\nWrite ${EXTRA} ADDITIONAL keyword search queries that cover aspects the existing ones MISS.`
        + ` Each 3-8 words, lexically different from the existing ones. Return JSON: {"queries":["...", ...]}`;
      const r = await generateJsonWithRetry<{ queries: string[] }>({
        client: llm, messages: [{ role: "user", content: p }], temperature: 0, maxTokens: 2048,
        stage: "query_expansion_probe",
        validate: (v: any) => Array.isArray(v?.queries)
          ? { ok: true, value: { queries: v.queries.map(String) } }
          : { ok: false, message: "expected {queries:[...]}" },
      });
      extra = (r.value.queries ?? []).slice(0, EXTRA);   // 驗證失敗會 throw，走外面的 catch
    } catch { extra = []; }

    const all = [...queries, ...extra];
    // 權重照 config：anchor 1、query2doc 1、facet 0.25。新增的當 facet 看待。
    wts[qid] = all.map((_, i) => (i < 2 ? 1 : 0.25));
    lists[qid] = [];
    const seen = new Set<string>();
    for (let i = 0; i < all.length; i++) {
      const hits = await search(all[i]);
      lists[qid].push(hits);
      for (const d of hits) seen.add(d);
      await sleep(150);
    }
    if (stages.length < all.length) {
      for (let i = stages.length; i < all.length; i++) {
        stages.push(i === 0 ? "anchor" : i === 1 ? "+query2doc" : i < queries.length ? `+facet${i - 1}` : `+新增${i - queries.length + 1}`);
      }
    }
    process.stderr.write(`  ${qid}: ${queries.length} 條原有 + ${extra.length} 條新增 → 聯集 ${seen.size} 篇\n`);
  }

  writeFileSync("runs/ladder/qexp_lists.json", JSON.stringify({ lists, wts, stages }));

  /** 加權 RRF（rrf_k=60，與 config 一致），回傳融合後的排名。 */
  const fuse = (qid: string, upto: number): string[] => {
    const s: Record<string, number> = {};
    for (let j = 0; j <= upto && j < lists[qid].length; j++) {
      const w = wts[qid][j];
      lists[qid][j].forEach((d, r) => { s[d] = (s[d] ?? 0) + w / (60 + r + 1); });
    }
    return Object.keys(s).sort((a, b) => s[b] - s[a]);
  };
  /** 三份 qrels 各算一次再平均；cut=Infinity 即聯集召回。 */
  const recallAt = (upto: number, cut: number): number => {
    const per: number[] = [];
    for (const rel of Object.values(Q)) {
      const a: number[] = [];
      for (const qid of Object.keys(lists)) {
        const gold = rel[qid]; if (!gold?.size) continue;
        const top = new Set(fuse(qid, upto).slice(0, cut === Infinity ? undefined : cut));
        let h = 0; for (const d of gold) if (top.has(d)) h++;
        a.push(h / gold.size);
      }
      if (a.length) per.push(a.reduce((x, y) => x + y, 0) / a.length);
    }
    return per.reduce((x, y) => x + y, 0) / per.length;
  };

  console.log(`\n擴查詢的邊際效益｜${traces.length} 題｜rel>=2｜三份 qrels 平均｜加權 RRF k=60\n`);
  console.log(`${"累積到".padEnd(13)}${"聯集篇數".padStart(10)}${"聯集召回".padStart(11)}${"邊際".padStart(9)}${"│".padStart(3)}${"RRF R@1000".padStart(12)}${"邊際".padStart(9)}`);
  console.log("─".repeat(69));
  let pu = 0, pk = 0;
  for (let i = 0; i < stages.length; i++) {
    const u = recallAt(i, Infinity), k = recallAt(i, 1000);
    const n = Object.keys(lists).map((q) => fuse(q, i).length).reduce((x, y) => x + y, 0) / Object.keys(lists).length;
    const d = (v: number, p: number) => (i ? `${v - p >= 0 ? "+" : ""}${(v - p).toFixed(4)}` : "—");
    console.log(`${stages[i].padEnd(13)}${n.toFixed(0).padStart(10)}${u.toFixed(4).padStart(11)}${d(u, pu).padStart(9)}${"│".padStart(3)}${k.toFixed(4).padStart(12)}${d(k, pk).padStart(9)}`);
    pu = u; pk = k;
  }
  console.log(`\n看最右欄。R@1000 飽和 = 擴查詢沒用；聯集漲但 R@1000 不動 = 撈得到排不上來，該修排序。`);
  console.log(`對照：現行 VFs 池 R@1000 = 0.2937、R@5000 = 0.4895（完美重排的上限）。`);
}
main();
