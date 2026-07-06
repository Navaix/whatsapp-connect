"""Claude API wrappers for the LLM pipelines. Digest is a summarization call."""
import logging

import anthropic

from .config import settings

log = logging.getLogger("llm")

_client: anthropic.Anthropic | None = None


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    return _client


DIGEST_SYSTEM = (
    "You summarize a day of WhatsApp group chat for a team. Produce a concise "
    "daily digest in Markdown: key updates, decisions, questions still open, and "
    "any action items with the person responsible. Be faithful to the messages — "
    "do not invent details. If the day was quiet, say so briefly."
)


def generate_digest(group_name: str, transcript: str) -> str:
    """One-shot summarization. transcript is 'Sender: text' lines for the day."""
    resp = client().messages.create(
        model=settings.digest_model,
        max_tokens=1500,
        system=DIGEST_SYSTEM,
        messages=[
            {
                "role": "user",
                "content": f"Group: {group_name}\n\nMessages:\n{transcript}",
            }
        ],
    )
    return "".join(b.text for b in resp.content if b.type == "text").strip()
