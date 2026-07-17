import json
import sys

REQUIRED_TOP_LEVEL_FIELDS = {"metadata", "references", "answer"}
REQUIRED_METADATA_FIELDS = {
    "team_id",
    "narrative_id",
    "narrative",
    "run_id",
    "run_desc",
}
MAX_ANSWER_WORDS = 1024
MAX_CITATIONS_PER_SENTENCE = 3


def validate(path):
    errors = []

    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            line = line.rstrip("\n")
            if not line:
                continue

            try:
                obj = json.loads(line)
            except json.JSONDecodeError as e:
                errors.append(f"line {lineno}: invalid JSON ({e})")
                continue

            if not isinstance(obj, dict):
                errors.append(f"line {lineno}: top-level JSON value is not an object")
                continue

            for field in REQUIRED_TOP_LEVEL_FIELDS:
                if field not in obj:
                    errors.append(f"line {lineno}: missing top-level field '{field}'")
            if not REQUIRED_TOP_LEVEL_FIELDS.issubset(obj):
                continue

            metadata = obj["metadata"]
            if not isinstance(metadata, dict):
                errors.append(f"line {lineno}: 'metadata' is not an object")
                continue
            for field in REQUIRED_METADATA_FIELDS:
                if field not in metadata:
                    errors.append(f"line {lineno}: metadata missing '{field}'")
            extra_metadata = set(metadata) - REQUIRED_METADATA_FIELDS
            if extra_metadata:
                errors.append(
                    f"line {lineno}: metadata has unsupported field(s): "
                    f"{sorted(extra_metadata)}"
                )
            for field in REQUIRED_METADATA_FIELDS:
                value = metadata.get(field)
                if not isinstance(value, str) or not value.strip():
                    errors.append(
                        f"line {lineno}: metadata.{field} must be a non-empty string"
                    )

            references = obj["references"]
            answer = obj["answer"]
            narrative_id = metadata.get("narrative_id", "?")

            if not isinstance(references, list):
                errors.append(f"line {lineno} (topic {narrative_id}): 'references' is not a list")
                continue
            if not isinstance(answer, list):
                errors.append(f"line {lineno} (topic {narrative_id}): 'answer' is not a list")
                continue

            cited_indices = set()
            answer_word_count = 0
            for i, sentence in enumerate(answer):
                if not isinstance(sentence, dict):
                    errors.append(
                        f"line {lineno} (topic {narrative_id}): answer[{i}] is not an object"
                    )
                    continue
                if "text" not in sentence or "citations" not in sentence:
                    errors.append(
                        f"line {lineno} (topic {narrative_id}): answer[{i}] missing "
                        "'text' or 'citations'"
                    )
                    continue
                if not isinstance(sentence["text"], str) or not sentence["text"].strip():
                    errors.append(
                        f"line {lineno} (topic {narrative_id}): answer[{i}].text is empty"
                    )
                else:
                    answer_word_count += len(sentence["text"].split())
                citations = sentence["citations"]
                if not isinstance(citations, list):
                    errors.append(
                        f"line {lineno} (topic {narrative_id}): answer[{i}].citations "
                        "is not a list"
                    )
                    continue
                if not citations:
                    errors.append(
                        f"line {lineno} (topic {narrative_id}): answer[{i}] has no citations "
                        "(every sentence must be grounded)"
                    )
                if len(citations) > MAX_CITATIONS_PER_SENTENCE:
                    errors.append(
                        f"line {lineno} (topic {narrative_id}): answer[{i}] has "
                        f"{len(citations)} citations; maximum is "
                        f"{MAX_CITATIONS_PER_SENTENCE}"
                    )
                if len(set(c for c in citations if type(c) is int)) != len(citations):
                    errors.append(
                        f"line {lineno} (topic {narrative_id}): answer[{i}] has "
                        "duplicate or non-integer citations"
                    )
                for c in citations:
                    if type(c) is not int or c < 0 or c >= len(references):
                        errors.append(
                            f"line {lineno} (topic {narrative_id}): answer[{i}] citation "
                            f"{c!r} is not a valid index into references (len={len(references)})"
                        )
                        continue
                    cited_indices.add(c)

            if answer_word_count > MAX_ANSWER_WORDS:
                errors.append(
                    f"line {lineno} (topic {narrative_id}): answer has "
                    f"{answer_word_count} words; maximum is {MAX_ANSWER_WORDS}"
                )

            uncited = set(range(len(references))) - cited_indices
            if uncited:
                uncited_docids = [references[i] for i in sorted(uncited)]
                errors.append(
                    f"line {lineno} (topic {narrative_id}): references not cited by any "
                    f"sentence: {uncited_docids}"
                )

            string_references = [docid for docid in references if isinstance(docid, str)]
            if len(set(string_references)) != len(string_references):
                errors.append(
                    f"line {lineno} (topic {narrative_id}): 'references' contains duplicates"
                )
            for i, docid in enumerate(references):
                if not isinstance(docid, str) or not docid.strip():
                    errors.append(
                        f"line {lineno} (topic {narrative_id}): references[{i}] "
                        "must be a non-empty string"
                    )

    return errors


def main():
    if len(sys.argv) < 2:
        print("usage: python src/validate_rag_output.py <rag_output_file>")
        sys.exit(1)

    errors = validate(sys.argv[1])

    if errors:
        print(f"FAILED: {len(errors)} issue(s) found")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)

    print("All checks passed.")


if __name__ == "__main__":
    main()
