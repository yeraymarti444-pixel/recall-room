"""What a role saves to Meko when it finishes: its decisions, with reasons, and the ledger's seal."""

from __future__ import annotations

import json

from .desk import READS, SUBJECT, Case


def handoff(case: Case, role: str) -> dict:
    """The arguments for Meko's `conversation_add_message`. `metadata` is a JSON string, as Meko asks."""
    mine = [e for e in case.entries if e["role"] == role]
    made = [e for e in case.decisions() if e["role"] == role]
    lines = [f"[{e['n']}] {e['tool']} {e['arguments'][SUBJECT[e['tool']]]}: {e['because']}" for e in made]
    return {
        "output": "\n".join(lines) or "No decisions.",
        "metadata": json.dumps({
            "role": role,
            "look_ups": sum(e["tool"] in READS for e in mine),
            "refused": sum(not e["answer"]["ok"] for e in mine),
            "decisions": {str(e["n"]): e["hash"][:12] for e in made},
            "seal": case.entries[-1]["hash"] if case.entries else "",
        }, separators=(",", ":")),
    }
