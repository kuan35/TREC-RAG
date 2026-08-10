// RAG 最後保命符：對缺答案的題直接產出格式合法的 extractive 答案（零 LLM）。
//
//   npx tsx tools/rag_last_resort.ts                       # 只列出缺題
//   npx tsx tools/rag_last_resort.ts --qids rag2026-3,...  # 補指定題（人工確認的閘門）
//
// 做法：anchor BM25 前 12 篇 → 每篇抽前 2–3 句 → 一句一引用 → 寫
// <qid>.rag-draft.json ＋ completed status。之後跑一次 w5c 彙整輪合併進 jsonl。
// 分數不會好，但 strict 驗證與官方格式全過 —— 缺題會讓整份 jsonl 無效，這個不會。
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { join, resolve } from "node:path";

const RUN = resolve("runs/ladder/W5c-official119");
const TOPICS = "/tmp2/intern/kuan/TREC-RAG/data/topics/trec_rag_2026_queries.tsv";
const BASE = (process.env.PYSERINI_BASE_URL || "http://api.castorini.uwaterloo.ca").replace(/\/+$/, "");
const TOKEN = process.env.PYSERINI_API_TOKEN?.trim();
const INDEX = process.env.PYSERINI_INDEX || "climbmix-400b";

async function jfetch(url: string, tries = 5): Promise<any> {
  for (let a = 1; a <= tries; a++) {
    try {
      const r = await fetch(url, { headers: TOKEN ? { authorization: `Bearer ${TOKEN}` } : {} });
      if (r.ok) return await r.json();
      if (![429, 500, 502, 503, 504].includes(r.status)) throw new Error(`HTTP ${r.status}`);
    } catch (e) { if (a === tries) throw e; }
    await new Promise((z) => setTimeout(z, 1500 * a + Math.random() * 1000));
  }
}

function sentencesOf(text: string): string[] {
  // 保守斷句：句號/問號/驚嘆號＋空白。抽 15–60 詞的句子，避免斷片與超長句。
  return (text.replace(/\s+/g, " ").match(/[^.!?]{10,400}[.!?]/g) ?? [])
    .map((s) => s.trim())
    .filter((s) => { const w = s.split(" ").length; return w >= 15 && w <= 60; });
}

async function buildOne(qid: string, narrative: string): Promise<void> {
  const sr = await jfetch(`${BASE}/v1/${INDEX}/search?` + new URLSearchParams({ query: narrative, hits: "30" }));
  const cands: any[] = (sr.candidates ?? []).filter((c: any) => typeof c.docid === "string");
  const refs: string[] = [];
  const answer: { text: string; citations: number[] }[] = [];
  let words = 0;
  for (const c of cands) {
    if (refs.length >= 12 || words > 900) break;
    let text: string = typeof c.doc === "string" ? c.doc : "";
    if (!text) {
      try { const d = await jfetch(`${BASE}/v1/${INDEX}/doc/${encodeURIComponent(c.docid)}`); text = d.doc ?? d.text ?? ""; } catch { continue; }
    }
    const sents = sentencesOf(text).slice(0, 3);
    if (!sents.length) continue;
    const ri = refs.length;
    refs.push(c.docid);
    for (const s of sents) {
      const w = s.split(" ").length;
      if (words + w > 1000) break;
      answer.push({ text: s, citations: [ri] });
      words += w;
    }
  }
  if (!answer.length) throw new Error(`${qid}: 抽不出任何句子`);
  const obj = {
    metadata: {
      team_id: "2026 cfda rag", run_id: "cfda-w5c", narrative_id: qid, narrative,
      title: "", type: "automatic", prompt: "extractive-fallback-v1",
      run_desc: "Extractive fallback (no LLM): top BM25 documents, leading sentences, one citation per sentence.",
    },
    references: refs, answer,
  };
  writeFileSync(join(RUN, "topics", `${qid}.rag-draft.json`), JSON.stringify(obj));
  writeFileSync(join(RUN, "topics", `${qid}.status.json`),
    JSON.stringify({ topic_id: qid, status: "completed", stop_reason: "extractive_fallback", iterations: 0 }));
  console.log(`  ${qid}: ${answer.length} 句 ${words} 詞 ${refs.length} refs ✓`);
}

async function main() {
  const args = process.argv.slice(2);
  const only = args.includes("--qids") ? args[args.indexOf("--qids") + 1].split(",") : null;
  const topics = readFileSync(TOPICS, "utf8").split("\n").filter(Boolean)
    .map((l) => { const [qid, narrative] = l.split("\t"); return { qid, narrative }; });
  const missing = topics.filter((t) => {
    const sp = join(RUN, "topics", `${t.qid}.status.json`);
    if (!existsSync(sp)) return true;
    try { return JSON.parse(readFileSync(sp, "utf8")).status !== "completed"; } catch { return true; }
  });
  if (!only) {
    console.log(`缺 ${missing.length} 題：${missing.map((t) => t.qid).join(" ") || "（無）"}`);
    console.log("要補請帶 --qids …（人工確認閘門）");
    return;
  }
  for (const q of only) {
    const t = topics.find((x) => x.qid === q);
    if (!t) { console.error(`未知 qid ${q}`); continue; }
    await buildOne(t.qid, t.narrative);
  }
  console.log("補完 —— 跑一次 w5c 彙整輪合併進 jsonl，再 finalize。");
}
main();
