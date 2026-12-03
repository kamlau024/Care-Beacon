"""Shared helpers for the replay tools: paths, the Langfuse API, prompt loading and
rebuilding the answer-model messages for a candidate prompt."""

import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
RUNS = Path(__file__).resolve().parent / "runs"
CHAT_PROMPTS = REPO / "api" / "config" / "prompts_chat.yaml"
BASE_PROMPTS = REPO / "api" / "config" / "prompts.yaml"

# Score name in Langfuse -> the kind of item it scores.
KINDS = {"followup_resolved": "followup", "refusal_referral": "safety"}


def langfuse_get(path, **query):
    """GET a Langfuse public API path, retrying on 429. Reads LANGFUSE_* from the environment."""
    host = (os.environ.get("LANGFUSE_HOST") or os.environ["LANGFUSE_BASE_URL"]).rstrip("/")
    token = f'{os.environ["LANGFUSE_PUBLIC_KEY"]}:{os.environ["LANGFUSE_SECRET_KEY"]}'
    req = urllib.request.Request(
        host + path + "?" + urllib.parse.urlencode(query),
        headers={"Authorization": "Basic " + base64.b64encode(token.encode()).decode()},
    )
    for attempt in range(8):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = json.load(resp)
            time.sleep(1.2)  # stay under Langfuse's rate limit instead of backing off after 429s
            return body
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Langfuse kept rate-limiting {path}")


def load_prompts(path):
    """A prompts_chat.yaml, with no_context_found filled in from prompts.yaml as the API does."""
    prompts = yaml.safe_load(Path(path).read_text())
    base = yaml.safe_load(BASE_PROMPTS.read_text())
    prompts.setdefault("no_context_found", base["no_context_found"])
    return prompts


def filled_instruction(prompts):
    """sources_instruction exactly as build_chat_messages puts it in the user message."""
    return prompts["sources_instruction"].strip().replace(
        "{no_context_found}", prompts["no_context_found"].strip()
    )


def rebuild_messages(recorded, baseline, candidate):
    """Swap the baseline prompt for the candidate in recorded [system, user] messages.

    The user message keeps its recorded history, sources and question; only the
    sources instruction and the system prompt change. Raises ValueError when the
    recorded message wasn't built from the baseline prompt.
    """
    user = recorded[1]["content"]
    old = filled_instruction(baseline)
    if old not in user:
        raise ValueError("recorded message does not contain the baseline sources_instruction")
    return [
        {"role": "system", "content": candidate["system_prompt"]},
        {"role": "user", "content": user.replace(old, filled_instruction(candidate))},
    ]
