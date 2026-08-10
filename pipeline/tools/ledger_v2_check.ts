// 驗證 evidence_ledger_v2 的移植是否忠實：斷言逐條對應
// annie/peiju/tests/trec-rag-2026/agentic_rag_v2.test.ts 裡的原始測試。
// 不打任何 API。用法：npx tsx tools/ledger_v2_check.ts
import assert from "node:assert";
import { ExposureLedger, enforceAnswerPlan, minimumCoveredAnswerSentences, LedgerViolation } from "../src/trec-rag-2026/agentic-rag/evidence_ledger_v2";

const Q1 = { id: "Q1", original_text: "how partnerships improve recruitment", priority: "required" as const };
const ok = (name: string) => console.log(`  ✅ ${name}`);

// ── 原測試：records evidence only for exposed passages ──────────────────
{
  const ledger = new ExposureLedger();
  ledger.expose("d1", "Pipeline partnerships with nursing schools can improve recruitment.");
  const rec = ledger.recordEvidence({
    docid: "d1", subquestion_ids: ["Q1"],
    exact_quote: "Pipeline partnerships with nursing schools can improve recruitment.",
    claim: "Pipeline partnerships can improve recruitment.",
  });
  assert.equal(rec.evidence_id, "evidence-1");
  assert.equal(ledger.records[0].claim, "Pipeline partnerships can improve recruitment.");
  ok("exposed passage → evidence-1，claim 存下來");

  assert.throws(() => ledger.recordEvidence({
    docid: "d1", subquestion_ids: ["Q1"],
    exact_quote: "This passage was not exposed and is invented.",
    claim: "Invented claim.",
  }), LedgerViolation);
  ok("捏造的引文 → 拋錯");
}

// ── 原測試：evidence-ledger-v2 requires depth for explanatory coverage ──
{
  assert.equal(minimumCoveredAnswerSentences(Q1), 2);
  assert.equal(minimumCoveredAnswerSentences({ ...Q1, original_text: "Morocco's location" }), 1);
  ok("解釋型子問題要 2 句、原子事實型 1 句");
}

// ── 原測試：一句撐不起解釋型子問題 → 拋錯；補第二句 → 通過 ─────────────
{
  const ledger = new ExposureLedger();
  ledger.expose("shard_A", "Pipeline partnerships with nursing schools can improve recruitment.\nThey may also support retention through mentoring.");
  const first = ledger.recordEvidence({
    docid: "shard_A", subquestion_ids: ["Q1"],
    exact_quote: "Pipeline partnerships with nursing schools can improve recruitment.",
    claim: "Pipeline partnerships can improve recruitment.",
  }).evidence_id;
  const s1 = { text: "Pipeline partnerships can improve recruitment.", citations: ["shard_A"], evidence_ids: [first] };

  assert.throws(
    () => enforceAnswerPlan({ ledger, answerPlan: [s1], subquestions: [Q1], policy: "evidence-ledger-v2" }),
    /at least 2 distinct evidence-backed answer sentences/,
  );
  ok("只有 1 句代表解釋型子問題 → 拋錯（訊息與原版一致）");

  const second = ledger.recordEvidence({
    docid: "shard_A", subquestion_ids: ["Q1"],
    exact_quote: "They may also support retention through mentoring.",
    claim: "Mentoring partnerships may also support retention.",
  }).evidence_id;
  const s2 = { text: "Mentoring partnerships may also support retention.", citations: ["shard_A"], evidence_ids: [second] };
  const verified = enforceAnswerPlan({ ledger, answerPlan: [s1, s2], subquestions: [Q1], policy: "evidence-ledger-v2" });
  assert.equal(verified.length, 2);
  ok("補到 2 句 → 通過");

  // v1 政策只要求 1 句
  assert.equal(enforceAnswerPlan({ ledger, answerPlan: [s1], subquestions: [Q1], policy: "evidence-ledger-v1" }).length, 1);
  ok("evidence-ledger-v1 只要求 1 句");
}

// ── 四條硬規則各自的反例 ────────────────────────────────────────────────
{
  const mk = () => {
    const l = new ExposureLedger();
    l.expose("A", "Alpha corporation opened a plant in Toledo in 1998.");
    l.expose("B", "Beta industries closed its Akron facility in 2004.");
    return l;
  };
  const evA = (l: ExposureLedger, claim: string) => l.recordEvidence({
    docid: "A", subquestion_ids: ["Q1"], exact_quote: "Alpha corporation opened a plant in Toledo in 1998.", claim,
  }).evidence_id;

  // 規則 3：claim 必須等於句子
  let l = mk();
  let id = evA(l, "A different claim from the sentence.");
  assert.throws(() => enforceAnswerPlan({ ledger: l, answerPlan: [{ text: "Alpha opened a Toledo plant in 1998.", citations: ["A"], evidence_ids: [id] }], subquestions: [Q1], policy: "evidence-ledger-v1" }),
    /claim exactly equal to the final sentence text/);
  ok("規則 3：claim ≠ 句子 → 拋錯");

  // 規則 4a：第一個 citation 必須是第一筆 record 的 docid
  l = mk(); id = evA(l, "Alpha opened a Toledo plant in 1998.");
  assert.throws(() => enforceAnswerPlan({ ledger: l, answerPlan: [{ text: "Alpha opened a Toledo plant in 1998.", citations: ["B", "A"], evidence_ids: [id] }], subquestions: [Q1], policy: "evidence-ledger-v1" }),
    /first citation must be the docid of its first evidence record/);
  ok("規則 4a：第一個 citation 對不上第一筆 record → 拋錯");

  // 規則 4b：citation 沒有對應的 evidence record
  l = mk(); id = evA(l, "Alpha opened a Toledo plant in 1998.");
  assert.throws(() => enforceAnswerPlan({ ledger: l, answerPlan: [{ text: "Alpha opened a Toledo plant in 1998.", citations: ["A", "B"], evidence_ids: [id] }], subquestions: [Q1], policy: "evidence-ledger-v1" }),
    /citation lacks a matching evidence record/);
  ok("規則 4b：citation 沒有對應的 record → 拋錯");

  // 規則 5：引用沒被曝光過的文件
  l = mk(); id = evA(l, "Alpha opened a Toledo plant in 1998.");
  assert.throws(() => enforceAnswerPlan({ ledger: l, answerPlan: [{ text: "Alpha opened a Toledo plant in 1998.", citations: ["A", "NEVER_READ"], evidence_ids: [id] }], subquestions: [Q1], policy: "evidence-ledger-v1" }),
    /citation was not exposed/);
  ok("規則 5：引用沒讀過的文件 → 拋錯");

  // exact_quote 太短
  l = mk();
  assert.throws(() => l.recordEvidence({ docid: "A", subquestion_ids: ["Q1"], exact_quote: "too short", claim: "x" }),
    /at least 20 characters/);
  ok("exact_quote < 20 字元 → 拋錯");
}

console.log("\n全部通過 —— 移植與 annie/peiju 的原始測試斷言一致。");
