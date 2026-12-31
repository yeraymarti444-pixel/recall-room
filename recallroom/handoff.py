"""What a role saves to Meko when it finishes, and how a case is rebuilt from what Meko holds."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .desk import READS, SUBJECT, Case


LINE = re.compile(r"^\[(\d+)\] (\w+) (\S+): (.+)$")


def handoff(case: Case, role: str) -> dict:
    """The arguments for Meko's `conversation_add_message`. `metadata` is a JSON string, as Meko asks."""
    mine = [e for e in case.entries if e["role"] == role]
    made = [e for e in case.decisions() if e["role"] == role]
    lines = [f"[{e['n']}] {e['tool']} {e['arguments'][SUBJECT[e['tool']]]}: {e['because']}" for e in made]
    told = {e["n"] for e in made}
    return {
        "output": "\n".join(lines) or "No decisions.",
        "metadata": json.dumps({
            "role": role,
            "look_ups": sum(e["tool"] in READS for e in mine),
            "refused": sum(not e["answer"]["ok"] for e in mine),
            "decisions": {str(e["n"]): e["hash"][:12] for e in made},
            # Every step, so the case can be rebuilt from Meko alone. A decision's reason is in the output.
            "steps": [[e["n"], e["tool"], e["arguments"], e["evidence"], "" if e["n"] in told else e["because"]] for e in mine],
            "seal": mine[-1]["hash"] if mine else "",
        }, separators=(",", ":")),
    }


def restore(folder: str | Path, exported: dict) -> Case:
    """Rebuild a case from its turns in Meko, and refuse it unless every turn's seal comes out the same."""
    folder, steps = Path(folder), {}
    if (folder / "ledger.jsonl").exists():
        raise ValueError("this case still has its ledger")
    for turn in exported["messages"]:
        saved = turn["metadata"]
        reasons = {int(m[1]): m[4] for m in map(LINE.match, turn["output"].splitlines()) if m}
        for n, tool, arguments, evidence, because in saved["steps"]:
            steps[n] = (saved["role"], tool, arguments, reasons.get(n, because), evidence)
    if sorted(steps) != list(range(1, len(steps) + 1)):
        raise ValueError("Meko does not hold every step of this case")
    case = Case(folder)
    entries = [case._run(*steps[n]) for n in sorted(steps)]
    if not {t["metadata"]["seal"] for t in exported["messages"]} <= {e["hash"] for e in entries}:
        raise ValueError("the rebuilt case does not match the seals in Meko")
    (folder / "ledger.jsonl").write_text("".join(json.dumps(case.kept(e)) + "\n" for e in entries), encoding="utf-8")
    case.about["rebuilt_after"] = len(entries)
    (folder / "case.json").write_text(json.dumps(case.about) + "\n", encoding="utf-8")
    return case
