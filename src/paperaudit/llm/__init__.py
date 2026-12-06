"""LLM provider interface (design.md §3).

Two run modes:

* ``api``          — a provider below is instantiated from environment variables
                     (ANTHROPIC_API_KEY, OPENAI_API_KEY, OPENAI_BASE_URL, OLLAMA_HOST).
* ``agent-hosted`` — no provider is called by the tool. An external coding agent reads the
                     task files written to ``annotations/tasks/`` and writes JSON answers to
                     ``annotations/answers/``; the tool validates them against the schema and
                     checks that every annotation quotes source text verbatim.

Rules for every provider:
* structured output only (JSON schema);
* responses cached by prompt hash in ``logs/llm_cache/``; model id recorded;
* prompts never ask for DOIs, numbers or citations that are not in the supplied text.
"""

from __future__ import annotations

from typing import Any, Protocol


class Provider(Protocol):
    name: str
    model: str

    def complete_json(self, system: str, user: str, schema: dict[str, Any],
                      images: list[bytes] | None = None) -> dict[str, Any]: ...


def get_provider(role: str) -> Provider:
    """Return the provider configured for ``role`` ('proposer' | 'refuter' | 'annotator')."""
    raise NotImplementedError("LLM providers arrive in milestone M-b")
