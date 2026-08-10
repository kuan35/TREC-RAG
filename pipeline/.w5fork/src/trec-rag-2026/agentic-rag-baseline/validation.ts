import {
  CLIMBMIX_DOCID_RE,
  type AgenticRagBaselineConfig,
  type AgenticRagOutputObject,
  type RagReferenceNormalizationResult,
  type TopicIdentity,
  type ValidationIssue,
  type ValidationResult,
} from "./contracts";

export class AgenticRagValidationError extends Error {
  readonly issues: ValidationIssue[];

  constructor(message: string, issues: ValidationIssue[]) {
    super(message);
    this.name = "AgenticRagValidationError";
    this.issues = issues;
  }
}

export function parseRagOutputObjectJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch (error) {
    throw new AgenticRagValidationError("RAG output is not valid JSON.", [
      { code: "INVALID_JSON", message: error instanceof Error ? error.message : String(error) },
    ]);
  }
}

// 驗證之前的預處理：合併重複的 reference、丟掉越界的引用索引。
// ⚠️ 一定要在 validateRagOutputObject 之前做 —— 它無條件檢查 DUPLICATE_REFERENCE，
// 寫在它後面的去重是死程式碼（官方跑 rag2026-4/5 就是這樣掛的）。
// 越界引用（模型指向不存在的 reference）本來就是垃圾，丟掉；句子留著，
// citations 可以為空（官方明文允許）。references 含非字串時整段跳過，讓驗證器照常報錯。
function preNormalizeDraft(value: unknown, readDocids?: Set<string>): unknown {
  const v = value as any;
  if (!v || !Array.isArray(v.references) || !Array.isArray(v.answer)) return value;
  if (!v.references.every((r: unknown) => typeof r === "string")) return value;
  const refs: string[] = [];
  const byDoc = new Map<string, number>();
  const oldToNew = new Map<number, number>();
  (v.references as string[]).forEach((r, i) => {
    // 沒讀過的 docid（模型抄寫走樣／幻覺）直接丟 —— 引用它的句子會失去該引用
    //（citations 允許為空），比整題死在 REFERENCE_NOT_READ 嚴格更優。
    // 官方跑 rag2026-16/18/23 實例：模型偶爾在 references 寫出未讀 docid。
    if (readDocids && readDocids.size > 0 && !readDocids.has(r)) return;
    const existing = byDoc.get(r);
    if (existing !== undefined) { oldToNew.set(i, existing); return; }
    byDoc.set(r, refs.length);
    oldToNew.set(i, refs.length);
    refs.push(r);
  });
  const answer = v.answer.map((s: any) => {
    if (!s || !Array.isArray(s.citations)) return s;
    const mapped: unknown[] = [];
    for (const c of s.citations) {
      if (typeof c === "number" && Number.isInteger(c)) {
        const m = oldToNew.get(c);
        if (m !== undefined && !mapped.includes(m)) mapped.push(m);
      } else if (!mapped.includes(c)) {
        mapped.push(c);
      }
    }
    return { ...s, citations: mapped };
  });
  return { ...v, references: refs, answer };
}

export function normalizeRagOutputObjectReferences(
  value: unknown,
  args: { config: AgenticRagBaselineConfig; topic: TopicIdentity; readDocids: Set<string> },
): RagReferenceNormalizationResult {
  value = preNormalizeDraft(value, args.readDocids);
  const draft = validateRagOutputObject(value, args, { allowUncitedReferences: true });
  const citedReferenceIndices = new Set<number>();
  for (const sentence of draft.answer) for (const citation of sentence.citations) citedReferenceIndices.add(citation);

  const oldToNew = new Map<number, number>();
  const references: string[] = [];
  // 同一個 docid 出現在兩個索引時合併成一個 —— codex 版的 sol 剛好都給不重複的
  // 清單，API 版會重複，然後 DUPLICATE_REFERENCE 讓整題掛掉。合併不改語意。
  const indexByDocid = new Map<string, number>();
  draft.references.forEach((reference, oldIndex) => {
    if (!citedReferenceIndices.has(oldIndex)) return;
    const existing = indexByDocid.get(reference);
    if (existing !== undefined) {
      oldToNew.set(oldIndex, existing);
      return;
    }
    indexByDocid.set(reference, references.length);
    oldToNew.set(oldIndex, references.length);
    references.push(reference);
  });

  const normalized: AgenticRagOutputObject = {
    metadata: draft.metadata,
    references,
    answer: draft.answer.map((sentence) => ({
      text: sentence.text,
      citations: [...new Set(sentence.citations.map((citation) => {
        const remapped = oldToNew.get(citation);
        if (remapped === undefined) {
          throw new AgenticRagValidationError("Citation could not be remapped after reference normalization.", [
            { code: "CITATION_REMAP_FAILED", message: `citation ${citation} has no retained reference` },
          ]);
        }
        return remapped;
      }))],
    })),
  };

  const strictlyValidated = validateRagOutputObject(normalized, args);
  return { ragObject: strictlyValidated, removedReferenceCount: draft.references.length - references.length };
}

export function validateRagOutputObjectStrict(
  value: unknown,
  args: { config: AgenticRagBaselineConfig; topic: TopicIdentity; readDocids: Set<string> },
): ValidationResult {
  const issues = collectValidationIssues(value, args, { allowUncitedReferences: false });
  return { ok: issues.length === 0, issues };
}

export function validateRagOutputObject(
  value: unknown,
  args: { config: AgenticRagBaselineConfig; topic: TopicIdentity; readDocids: Set<string> },
  options: { allowUncitedReferences?: boolean } = {},
): AgenticRagOutputObject {
  const issues = collectValidationIssues(value, args, options);
  if (issues.length > 0) {
    // issue codes 一定要進訊息 —— status.json 只存 message，之前 API 煙霧測試
    // 失敗只留一句 "Invalid RAG output object."，完全無法診斷。
    throw new AgenticRagValidationError(
      `Invalid RAG output object: ${issues.map((i) => i.code).join(",").slice(0, 300)}`,
      issues,
    );
  }
  return value as AgenticRagOutputObject;
}

function collectValidationIssues(
  value: unknown,
  args: { config: AgenticRagBaselineConfig; topic: TopicIdentity; readDocids: Set<string> },
  options: { allowUncitedReferences?: boolean },
): ValidationIssue[] {
  const issues: ValidationIssue[] = [];
  if (!isRecord(value)) return [{ code: "INVALID_SHAPE", message: "RAG output must be an object." }];
  requireExactKeys(value, ["metadata", "references", "answer"], "top-level", issues);

  const metadata = value.metadata;
  if (!isRecord(metadata)) {
    issues.push({ code: "INVALID_METADATA", message: "metadata must be an object." });
  } else {
    // v0.6.0: required keys must be present; extra participant-defined keys allowed.
    for (const key of ["team_id", "run_id", "run_desc", "type", "narrative_id", "title", "narrative", "prompt"]) {
      if (!(key in metadata)) issues.push({ code: "MISSING_METADATA_KEY", message: `metadata.${key} is required.` });
    }
    if (typeof metadata.team_id !== "string" || metadata.team_id.trim() === "") {
      issues.push({ code: "INVALID_TEAM_ID", message: "metadata.team_id must be non-empty." });
    }
    if (metadata.run_id !== args.config.runId) {
      issues.push({ code: "RUN_ID_MISMATCH", message: "metadata.run_id must match config run_id." });
    }
    if (metadata.type !== "automatic") {
      issues.push({ code: "INVALID_TYPE", message: 'metadata.type must equal "automatic".' });
    }
    if (metadata.narrative_id !== args.topic.qid) {
      issues.push({ code: "NARRATIVE_ID_MISMATCH", message: "metadata.narrative_id must preserve qid exactly." });
    }
    if (metadata.title !== "") {
      issues.push({ code: "INVALID_DEV_TITLE", message: 'metadata.title must equal "" in dev mode.' });
    }
    if (metadata.narrative !== args.topic.narrative) {
      issues.push({ code: "NARRATIVE_MISMATCH", message: "metadata.narrative must preserve narrative exactly." });
    }
    if (metadata.prompt !== args.config.promptVersion) {
      issues.push({ code: "PROMPT_VERSION_MISMATCH", message: "metadata.prompt must match configured prompt version." });
    }
  }

  const references = value.references;
  if (!Array.isArray(references)) {
    issues.push({ code: "INVALID_REFERENCES", message: "references must be an array." });
  }
  const referenceStrings = Array.isArray(references) ? validateReferences(references, args.readDocids, issues) : [];

  const citedReferenceIndices = new Set<number>();
  const answer = value.answer;
  if (!Array.isArray(answer) || answer.length === 0) {
    issues.push({ code: "INVALID_ANSWER", message: "answer must be a non-empty array." });
  } else {
    answer.forEach((sentence, sentenceIndex) => {
      if (!isRecord(sentence)) {
        issues.push({ code: "INVALID_ANSWER_SENTENCE", message: `answer[${sentenceIndex}] must be an object.` });
        return;
      }
      requireExactKeys(sentence, ["text", "citations"], `answer[${sentenceIndex}]`, issues);
      if (typeof sentence.text !== "string" || sentence.text.trim() === "") {
        issues.push({ code: "INVALID_SENTENCE_TEXT", message: `answer[${sentenceIndex}].text must be non-empty.` });
      }
      if (!Array.isArray(sentence.citations)) {
        issues.push({ code: "INVALID_CITATIONS", message: `answer[${sentenceIndex}].citations must be an array.` });
        return;
      }
      // Per the 2026-07-29 rag-task.md update: an empty citations array is
      // structurally valid (support score 0 for weighted recall, excluded
      // from citation precision) - do not reject it.
      const seenInSentence = new Set<number>();
      sentence.citations.forEach((citation, citationIndex) => {
        if (!Number.isInteger(citation)) {
          issues.push({ code: "INVALID_CITATION", message: `answer[${sentenceIndex}].citations[${citationIndex}] must be an integer.` });
          return;
        }
        if (citation < 0 || citation >= referenceStrings.length) {
          issues.push({ code: "CITATION_OUT_OF_RANGE", message: `answer[${sentenceIndex}].citations[${citationIndex}] is out of range.` });
          return;
        }
        if (seenInSentence.has(citation)) {
          issues.push({ code: "DUPLICATE_SENTENCE_CITATION", message: `answer[${sentenceIndex}] has duplicate citation ${citation}.` });
        }
        seenInSentence.add(citation);
        citedReferenceIndices.add(citation);
      });
    });
  }

  if (!options.allowUncitedReferences) {
    referenceStrings.forEach((_reference, index) => {
      if (!citedReferenceIndices.has(index)) {
        issues.push({ code: "UNCITED_REFERENCE", message: `references[${index}] is not cited by any answer sentence.` });
      }
    });
  }

  return issues;
}

function validateReferences(references: unknown[], readDocids: Set<string>, issues: ValidationIssue[]): string[] {
  const referenceStrings: string[] = [];
  const seen = new Set<string>();
  references.forEach((reference, index) => {
    if (typeof reference !== "string" || reference.trim() === "") {
      issues.push({ code: "INVALID_REFERENCE", message: `references[${index}] must be a non-empty string.` });
      return;
    }
    if (reference !== reference.trim()) {
      issues.push({ code: "INVALID_REFERENCE", message: `references[${index}] must not contain leading/trailing whitespace.` });
    }
    if (!CLIMBMIX_DOCID_RE.test(reference)) {
      issues.push({ code: "INVALID_CLIMBMIX_DOCID", message: `references[${index}] is not a ClimbMix docid.` });
    }
    if (seen.has(reference)) issues.push({ code: "DUPLICATE_REFERENCE", message: `Duplicate reference: ${reference}` });
    seen.add(reference);
    if (!readDocids.has(reference)) {
      issues.push({ code: "REFERENCE_NOT_READ", message: `Cited reference was not in read docids: ${reference}` });
    }
    referenceStrings.push(reference);
  });
  return referenceStrings;
}

function requireExactKeys(value: Record<string, unknown>, expectedKeys: string[], label: string, issues: ValidationIssue[]): void {
  const expected = new Set(expectedKeys);
  for (const key of Object.keys(value)) {
    if (!expected.has(key)) issues.push({ code: "EXTRA_FIELD", message: `Unexpected field in ${label}: ${key}` });
  }
  for (const key of expectedKeys) {
    if (!Object.hasOwn(value, key)) issues.push({ code: "MISSING_FIELD", message: `Missing field in ${label}: ${key}` });
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
