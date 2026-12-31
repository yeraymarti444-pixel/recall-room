"""The desk the agents work at. It sits between them and the warehouse, and keeps the ledger.

Three things are enforced here, in code, whatever a prompt says:

1. Each role can use only its own tools.
2. A change needs a reason and evidence: earlier look-ups in this case that mention the very lot,
   shipment or customer being changed. No evidence, no change.
3. The ledger is a hash chain, so an edited entry shows. Each entry's hash also covers what the
   warehouse answered. The file keeps the first 12 characters of the hash; replaying gives back the rest.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from recalldesk import RecallDesk

READS = {"list_open_recalls", "get_recall", "search_lots", "get_lot", "list_repacks", "list_shipments", "get_customer"}
ROLES = {
    "scout": {"does": "finds every affected lot and says which look-alikes are safe", "writes": {"rule_out"}},
    "warden": {"does": "holds affected lots and stops shipments that carry them", "writes": {"hold_lot", "stop_shipment"}},
    "planner": {"does": "replaces stopped shipments from safe stock", "writes": {"rebook_shipment", "backorder_shipment"}},
    "herald": {"does": "notifies customers and closes the recall", "writes": {"send_recall_notice", "close_recall"}},
}
SUBJECT = {"rule_out": "lot_id", "hold_lot": "lot_id", "stop_shipment": "shipment_id", "rebook_shipment": "shipment_id",
           "backorder_shipment": "shipment_id", "send_recall_notice": "customer_id", "close_recall": "recall_id"}


def digest(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def mentions(value, wanted: str) -> bool:
    """Whether a look-up's arguments or answer holds this exact id (not a longer id that contains it)."""
    if isinstance(value, dict):
        return any(mentions(v, wanted) for v in value.values())
    if isinstance(value, list):
        return any(mentions(v, wanted) for v in value)
    return value == wanted


class Case:
    """One recall. The world is rebuilt from the ledger each time, so a case can stop and resume."""

    def __init__(self, folder: str | Path) -> None:
        self.folder = Path(folder)
        self.about = json.loads((self.folder / "case.json").read_text(encoding="utf-8"))
        self.env = RecallDesk(self.about["level"], self.about["seed"], max_steps=10_000)
        self.task = self.env.reset()
        self.entries = []
        path = self.folder / "ledger.jsonl"
        for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
            kept = json.loads(line)
            entry = self._run(kept["role"], kept["tool"], kept["arguments"], kept["because"], kept["evidence"])
            if entry["hash"][:12] != kept["hash"]:
                raise ValueError(f"the ledger was changed at entry {entry['n']}")

    @classmethod
    def open(cls, folder: str | Path, level: str, seed: int) -> "Case":
        folder = Path(folder)
        folder.mkdir(parents=True)
        (folder / "case.json").write_text(json.dumps({"level": level, "seed": seed}) + "\n", encoding="utf-8")
        return cls(folder)

    def act(self, role: str, tool: str, arguments: dict | None = None, because: str = "", evidence: list[int] | None = None) -> dict:
        """Use a tool as a role, and write it down."""
        entry = self._run(role, tool, arguments or {}, because, evidence or [])
        with (self.folder / "ledger.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(self.kept(entry)) + "\n")
        return entry

    @staticmethod
    def kept(entry: dict) -> dict:
        """What the ledger file keeps of an entry."""
        return {k: entry[k] for k in ("role", "tool", "arguments", "because", "evidence")} | {"hash": entry["hash"][:12]}

    def _run(self, role: str, tool: str, arguments: dict, because: str, evidence: list[int]) -> dict:
        refusal = self._refusal(role, tool, arguments, because, evidence)
        if refusal:
            answer = {"ok": False, "error": refusal}
        elif tool == "rule_out":
            answer = {"ok": True, "result": {"lot_id": arguments["lot_id"], "ruled_out": True}}
        else:
            answer, _ = self.env.step(tool, arguments)
        entry = {"n": len(self.entries) + 1, "role": role, "tool": tool, "arguments": arguments, "because": because,
                 "evidence": evidence, "blocked": bool(refusal), "answer": answer,
                 "previous": self.entries[-1]["hash"] if self.entries else ""}
        entry["hash"] = digest(entry)
        self.entries.append(entry)
        return entry

    def _refusal(self, role: str, tool: str, arguments: dict, because: str, evidence: list[int]) -> str:
        if role not in ROLES:
            return f"no such role: {role}"
        if tool in READS:
            return ""
        if tool not in ROLES[role]["writes"]:
            return f"{role} may not use {tool}"
        if len(because.split()) < 4:
            return "give a reason in a full sentence"
        looked = [e for e in self.entries if e["n"] in evidence and e["tool"] in READS and e["answer"]["ok"]]
        if len(looked) != len(set(evidence)) or not looked:
            return "evidence must be the numbers of successful look-ups in this case"
        subject = arguments.get(SUBJECT[tool])
        if not any(mentions(e["answer"], subject) for e in looked):
            return f"none of that evidence mentions {subject}"
        return ""

    def decisions(self) -> list[dict]:
        return [e for e in self.entries if e["tool"] not in READS and e["answer"]["ok"]]

    def grade(self) -> dict:
        return self.env.grade()
