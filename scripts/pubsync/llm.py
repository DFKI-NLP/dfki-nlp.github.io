"""One-sentence paper summaries written by Claude from the paper's PDF (or its abstract), used in
news posts when Semantic Scholar has no TLDR for a paper.

Needs Anthropic API credentials (ANTHROPIC_API_KEY, or an `ant auth login` profile). Without them,
or with `claude_summaries: false` in authors.yaml, the abstract-based sentence is used instead.
"""
from __future__ import annotations

import base64
import os
import re
from pathlib import Path

MODEL = "claude-opus-5-5"
MAX_PDF_BYTES = 20 * 1024 * 1024   # base64 adds a third; the request limit is 32 MB

PROMPT = """You are writing for the news section of an academic NLP research group's website.

Summarize the paper "{title}" in one sentence of at most 40 words, for readers who know NLP but have
not read the paper. Say what the paper does or contributes and, if there is one, its main finding.
Start with "The paper", write in the third person and present tense, use plain text without
markdown, citations or hype words like "novel" or "groundbreaking". Reply with the sentence only."""


def _has_credentials() -> bool:
    if any(os.environ.get(v) for v in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE",
                                       "ANTHROPIC_FEDERATION_RULE_ID")):
        return True
    return (Path.home() / ".config" / "anthropic").is_dir()   # `ant auth login` profile


class Summarizer:
    """Lazily creates the client; disables itself for the rest of the run on auth/permission errors."""

    def __init__(self, enabled: bool = True):
        self.disabled_reason = ""
        self.enabled = enabled          # False: switched off on purpose, nothing to report
        self._client = None
        if not enabled:
            self.disabled_reason = "disabled in authors.yaml (claude_summaries: false)"
        elif not _has_credentials():
            self.disabled_reason = "no Anthropic API credentials (set ANTHROPIC_API_KEY)"

    @property
    def available(self) -> bool:
        return not self.disabled_reason

    def _get_client(self):
        if self._client is None:
            import anthropic
            self._client = anthropic.Anthropic()
        return self._client

    def summarize(self, title: str, pdf: bytes | None, abstract: str) -> str:
        """Returns the summary sentence, or "" if none could be produced."""
        if not self.available or not (pdf or abstract):
            return ""
        import anthropic

        content: list[dict] = []
        if pdf and len(pdf) <= MAX_PDF_BYTES:
            content.append({"type": "document",
                            "source": {"type": "base64", "media_type": "application/pdf",
                                       "data": base64.standard_b64encode(pdf).decode()}})
        else:
            content.append({"type": "text", "text": f"Title: {title}\n\nAbstract: {abstract}"})
        content.append({"type": "text", "text": PROMPT.format(title=title)})
        try:
            response = self._get_client().beta.messages.create(
                model=MODEL,
                max_tokens=16000,
                output_config={"effort": "low"},          # short, simple task
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",                       # a policy decline is retried on a fallback model
                messages=[{"role": "user", "content": content}],
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            self.disabled_reason = f"Anthropic API rejected the credentials ({e.status_code})"
            return ""
        except anthropic.AnthropicError:
            # rate limits / server errors are already retried by the SDK; give up on this paper
            # (this also covers a client that could not resolve any credentials)
            return ""
        if response.stop_reason in ("refusal", "max_tokens"):
            return ""
        text = " ".join(b.text for b in response.content if b.type == "text").strip()
        text = re.sub(r"\s+", " ", text).strip().strip('"')
        if not text:
            return ""
        return text if text.endswith((".", "!", "?")) else text + "."
