import time

import requests

from config import NCHC_API_BASE
from src.retriever import fetch_doc, search_climbmix


class NCHCError(Exception):
    pass


class NCHCClient:
    def __init__(self, api_key, base_url=NCHC_API_BASE):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def list_models(self):
        url = f"{self.base_url}/models"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        response = requests.get(url, headers=headers, timeout=30)
        if response.status_code != 200:
            raise NCHCError(
                f"list_models failed: {response.status_code} {response.text[:300]}"
            )
        return response.json()

    def chat(
        self,
        model,
        messages,
        tools=None,
        tool_choice=None,
        temperature=0.0,
        max_tokens=None,
        reasoning_effort=None,
        max_retries=8,
    ):
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {"model": model, "messages": messages}
        # temperature=None: omit the field entirely. Needed for OpenAI
        # reasoning-tier models (e.g. gpt-5-mini) that reject any explicit
        # temperature other than their default and error on temperature=0.0.
        if temperature is not None:
            payload["temperature"] = temperature
        # some reasoning-tier models (e.g. gpt-5.6-terra) reject function
        # tools on /chat/completions unless reasoning_effort is set to
        # "none" (the alternative is the separate /v1/responses endpoint).
        if reasoning_effort is not None:
            payload["reasoning_effort"] = reasoning_effort
        if tools:
            payload["tools"] = tools
        if tool_choice:
            payload["tool_choice"] = tool_choice
        if max_tokens:
            payload["max_tokens"] = max_tokens

        attempt = 0
        while True:
            try:
                response = requests.post(url, headers=headers, json=payload, timeout=60)
            except requests.exceptions.RequestException as e:
                attempt += 1
                if attempt > max_retries:
                    raise NCHCError(f"chat connection failed after {max_retries} retries: {e}")
                time.sleep(2 * attempt)
                continue

            if response.status_code == 429:
                attempt += 1
                if attempt > max_retries:
                    raise NCHCError(f"429 rate limited after {max_retries} retries")
                # NCHC's 429s here are "no backend deployment available right
                # now" (LiteLLM cooldown), not a per-caller pace limit, and
                # rarely send a Retry-After header - back off exponentially
                # (capped) instead of hammering a short fixed wait.
                default_wait = min(10 * (2**attempt), 90)
                wait_seconds = int(response.headers.get("Retry-After", default_wait))
                time.sleep(wait_seconds)
                continue

            if response.status_code == 200:
                return response.json()

            if response.status_code >= 500:
                attempt += 1
                if attempt > max_retries:
                    raise NCHCError(
                        f"chat failed after {max_retries} retries: "
                        f"{response.status_code} {response.text[:500]}"
                    )
                time.sleep(2 * attempt)
                continue

            raise NCHCError(
                f"chat failed: {response.status_code} {response.text[:500]}"
            )


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_climbmix",
            "description": (
                "Search the TREC RAG 2026 ClimbMix-400b corpus via the hosted "
                "Pyserini BM25 REST API. Returns up to `hits` ranked candidates "
                "with docid, rank, BM25 score, and a text snippet. Use to find "
                "evidence for the topic narrative or a specific sub-question."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural language search query.",
                    },
                    "hits": {
                        "type": "integer",
                        "description": "Number of ranked results (default 20).",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_doc",
            "description": (
                "Fetch the full text of one ClimbMix document by its exact docid "
                "(e.g. shard_00459_61697), when a search snippet isn't enough to "
                "decide whether to cite it."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "docid": {
                        "type": "string",
                        "description": (
                            "Exact ClimbMix docid returned by a prior "
                            "search_climbmix or fetch_doc call."
                        ),
                    },
                },
                "required": ["docid"],
            },
        },
    },
]


class EvidenceLog:
    """Tracks every docid a topic's tool calls have actually returned, so the
    citation post-processor can reject any docid the model cites but never
    retrieved."""

    def __init__(self):
        self._docs = {}

    def add(self, docid, snippet=None):
        if docid not in self._docs:
            self._docs[docid] = snippet

    def contains(self, docid):
        return docid in self._docs

    def all_docids(self):
        return list(self._docs.keys())


def _snippet(doc, max_chars=300):
    if doc is None:
        return ""
    text = doc.get("text", "") if isinstance(doc, dict) else str(doc)
    return text.strip().replace("\n", " ")[:max_chars]


def run_search_climbmix(query, token, evidence_log, hits=20):
    candidates = search_climbmix(query, hits, token, parse=True)
    results = []
    for c in candidates:
        docid = c["docid"]
        snippet = _snippet(c.get("doc"))
        evidence_log.add(docid, snippet)
        results.append(
            {
                "docid": docid,
                "rank": c["rank"],
                "score": c["score"],
                "snippet": snippet,
            }
        )
    return results


def run_fetch_doc(docid, token, evidence_log):
    doc = fetch_doc(docid, token, parse=True)
    text = doc.get("text", "") if isinstance(doc, dict) else str(doc)
    evidence_log.add(docid, _snippet(text))
    return {"docid": docid, "text": text}


def dispatch_tool_call(name, arguments, token, evidence_log, default_search_hits=20):
    if name == "search_climbmix":
        hits = int(arguments.get("hits", default_search_hits) or default_search_hits)
        return run_search_climbmix(arguments["query"], token, evidence_log, hits=hits)
    if name == "fetch_doc":
        return run_fetch_doc(arguments["docid"], token, evidence_log)
    raise ValueError(f"unknown tool: {name}")
