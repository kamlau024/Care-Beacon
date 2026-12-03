"""Unit tests for rebuilding answer-model messages. No network calls."""

import pytest

from evaluation.replay.common import filled_instruction, rebuild_messages


def _prompts(system, instruction):
    return {"system_prompt": system, "sources_instruction": instruction + "\n",
            "no_context_found": "No sources cover this.\n"}


def _recorded(prompts):
    user = "Sources:\n[1] A — B\ntext\n\n" + filled_instruction(prompts) + "\n\nQuestion:\nWhat is it?"
    return [{"role": "system", "content": prompts["system_prompt"]}, {"role": "user", "content": user}]


def test_filled_instruction_fills_no_context_found():
    p = _prompts("s", "Use the Sources. Otherwise say:\n{no_context_found}")
    assert filled_instruction(p) == "Use the Sources. Otherwise say:\nNo sources cover this."


def test_rebuild_swaps_system_prompt_and_instruction_only():
    old = _prompts("old system", "Old rule.\n{no_context_found}")
    new = _prompts("new system", "New rule.\n{no_context_found}")
    msgs = rebuild_messages(_recorded(old), old, new)
    assert msgs[0] == {"role": "system", "content": "new system"}
    assert msgs[1]["content"] == (
        "Sources:\n[1] A — B\ntext\n\nNew rule.\nNo sources cover this.\n\nQuestion:\nWhat is it?"
    )


def test_rebuild_rejects_a_recording_from_another_prompt():
    old = _prompts("s", "Old rule.")
    other = _prompts("s", "Something else.")
    with pytest.raises(ValueError):
        rebuild_messages(_recorded(other), old, _prompts("s", "New rule."))
