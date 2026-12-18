#!/usr/bin/env python3
"""PreToolUse hook: block Opus on my-scout, Opus on my-implementer without the
plan's `Model: opus` line in the prompt, and the costly built-in agent types.
"""
import json
import sys

FIXED_MODEL_TYPES = {"my-scout"}
# Built-in types that load the full tool and instruction set. "" is the default type.
DENIED_BUILTIN = ("", "general-purpose", "claude", "Explore", "Plan")


def check(data):
    """Return a deny reason, or None to allow."""
    if not isinstance(data, dict) or data.get("tool_name") not in ("Agent", "Task"):
        return None
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    agent = tool_input.get("subagent_type") or ""
    model = tool_input.get("model")
    if agent in FIXED_MODEL_TYPES and isinstance(model, str) and "opus" in model.lower():
        return (f"{agent} sets its own model: drop the `model` field, "
                "use `model: sonnet` for a lookup that traces code.")
    if agent == "my-implementer" and isinstance(model, str) and "opus" in model.lower():
        prompt = tool_input.get("prompt")
        if not isinstance(prompt, str) or "Model: opus" not in prompt:
            return ("Opus on my-implementer only for a plan task marked `Model: opus`: "
                    "copy that line from the plan into the prompt, else use `model: sonnet`.")
    if agent in DENIED_BUILTIN:
        return (f"Built-in agent type `{agent or 'general-purpose'}` is blocked: use "
                "my-scout for lookups, my-implementer for edits, "
                "my-reviewer for critiquing a plan.")
    return None


def main():
    try:
        data = json.load(sys.stdin)
        reason = check(data)
    except Exception:
        return
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}))


if __name__ == "__main__":
    main()
