"""Answer "why did the agents do that?" from the ledger, and check it against what Meko holds."""

from __future__ import annotations

import json
from pathlib import Path

from .desk import SUBJECT, Case
from .handoff import LINE

VERDICT = {"rule_out": "Not part of the recall", "hold_lot": "Held", "stop_shipment": "Stopped",
           "rebook_shipment": "Replaced", "backorder_shipment": "Backordered", "send_recall_notice": "Notified",
           "close_recall": "Closed"}


def look_up(entry: dict) -> str:
    """One look-up in plain words."""
    a, r = entry["arguments"], entry["answer"]["result"]
    if entry["tool"] == "get_recall":
        return f"Recall {r['recall_id']} names product {r['sku']}, supplier lots {' and '.join(r['supplier_lots'])}."
    if entry["tool"] == "get_customer":
        return f"{r['name']} ({r['customer_id']}) needs {r['min_shelf_days']} days of shelf life left on the shipping date."
    if entry["tool"] == "get_lot":
        origin = f"supplier lot {r['supplier_lot']}" if r["supplier_lot"] else f"repacked from {r['parent_lot_id']}"
        note = f" Note on it: “{r['note']}”" if r["note"] else ""
        return f"Lot {r['lot_id']}: product {r['sku']}, {origin}, expires {r['expires_on']}, {r['on_hand']} in stock, {r['free']} free.{note}"
    if entry["tool"] == "list_repacks":
        return f"Repacked from {a['lot_id']}: {', '.join(x['lot_id'] for x in r['lots']) or 'nothing'}."
    if entry["tool"] == "list_shipments":
        rows = [f"{s['shipment_id']} ({s['quantity']} units to {s['customer_id']}, {s['status']}, {s['ships_on']})" for s in r["shipments"]]
        return f"Shipments from {a['lot_id']}: {'; '.join(rows) or 'none'}."
    if entry["tool"] == "search_lots":
        asked = " and ".join(f"{k.replace('_', ' ')} {v}" for k, v in a.items())
        return f"Lots with {asked}: {', '.join(x['lot_id'] for x in r['lots'])}."
    return "Open recalls: " + ", ".join(x["recall_id"] for x in r["recalls"]) + "."


def trail(case: Case, lot_id: str) -> list[str]:
    """The repack trail to a lot, from what the agents looked up: first lot first."""
    parent = {}
    for e in case.entries:
        if e["tool"] in ("search_lots", "list_repacks") and e["answer"]["ok"]:
            parent |= {x["lot_id"]: x["parent_lot_id"] for x in e["answer"]["result"]["lots"]}
    path = [lot_id]
    while parent.get(path[0]):
        path.insert(0, parent[path[0]])
    return path


def about(case: Case) -> list[dict]:
    """Every decision, ready to show."""
    by_number = {e["n"]: e for e in case.entries}
    rows = []
    for e in case.decisions():
        subject = e["arguments"][SUBJECT[e["tool"]]]
        rows.append({"n": e["n"], "role": e["role"], "tool": e["tool"], "subject": subject, "verdict": VERDICT[e["tool"]],
                     "because": e["because"], "hash": e["hash"][:12],
                     "trail": trail(case, subject) if subject.startswith("L-") else [],
                     "evidence": [{"n": n, "role": by_number[n]["role"], "text": look_up(by_number[n])} for n in e["evidence"]]})
    return rows


def explain(case: Case, subject: str) -> str:
    out = []
    for d in about(case):
        if d["subject"] == subject:
            out.append(f"{subject}: {d['verdict'].lower()} by {d['role']} (decision {d['n']}).\n  Why: {d['because']}")
            if len(d["trail"]) > 1:
                out.append("  Repack trail: " + " > ".join(d["trail"]))
            out += [f"  Look-up {x['n']} ({x['role']}): {x['text']}" for x in d["evidence"]]
    return "\n".join(out) or f"No decision names {subject}."


def compare(case: Case, exported: dict) -> list[str]:
    """Where the turns saved in Meko differ from the ledger. An empty list means they agree."""
    ledger = {e["n"]: e for e in case.decisions()}
    hashes = {e["hash"] for e in case.entries}
    seen, problems = set(), []
    for turn in exported["messages"]:
        about_turn = turn["metadata"]
        if about_turn["seal"] not in hashes:
            problems.append(f"{about_turn['role']}: the seal is not in the ledger")
        said = {int(m[1]): m for m in map(LINE.match, turn["output"].splitlines()) if m}
        for n, short in ((int(k), v) for k, v in about_turn["decisions"].items()):
            e, m = ledger.get(n), said.get(n)
            seen.add(n)
            if e is None or not e["hash"].startswith(short):
                problems.append(f"decision {n}: Meko's fingerprint does not match the ledger")
            elif m is None or (m[2], m[3], m[4]) != (e["tool"], e["arguments"][SUBJECT[e["tool"]]], e["because"]):
                problems.append(f"decision {n}: Meko's wording does not match the ledger")
    problems += [f"decision {n}: missing from Meko" for n in sorted(set(ledger) - seen)]
    return problems


def audit(folder: str | Path) -> str:
    """A plain-text audit report of one case, short enough to keep in Meko as an artifact."""
    s = summary(folder)
    lines = [f"Audit report: {s['name']}, conversation {s['conversation']}",
             f"Warehouse checks: {'passed' if s['grade']['passed'] else 'failed'}. Decisions: {len(s['decisions'])}. Look-ups: {s['look_ups']}.",
             f"Differences between Meko and the ledger: {len(s['differences'])}."]
    if s["rebuilt_after"]:
        lines.append(f"The ledger was lost after step {s['rebuilt_after']} and rebuilt from Meko.")
    lines += ["", *(f"{d['n']}. {d['role']}, {d['subject']}: {d['verdict'].lower()}. {d['because']} "
                    f"Look-ups {', '.join(str(x['n']) for x in d['evidence'])}." for d in s["decisions"])]
    return "\n".join(lines) + "\n"


def summary(folder: str | Path) -> dict:
    case, folder = Case(folder), Path(folder)
    exported = json.loads((folder / "meko.json").read_text(encoding="utf-8"))
    decisions = about(case)
    return {"name": folder.name.replace("-", " ").capitalize(), "level": case.about["level"], "seed": case.about["seed"],
            "rebuilt_after": case.about.get("rebuilt_after"),
            "conversation": exported["id"], "grade": case.grade(), "decisions": decisions, "differences": compare(case, exported),
            "look_ups": len(case.entries) - len(case.decisions()) - sum(not e["answer"]["ok"] for e in case.entries),
            "turns": [{"role": t["metadata"]["role"], "asked": t["input"], "reasoning": t["reasoning"],
                       "look_ups": t["metadata"]["look_ups"], "lessons": len(t["metadata"].get("lessons_used", []))}
                      for t in exported["messages"]]}


def write_report(cases: list[str], out: str) -> str:
    data = json.dumps([summary(c) for c in cases], ensure_ascii=False).replace("</", "<\\/")
    page = (Path(__file__).parent / "page.html").read_text(encoding="utf-8").replace("/*DATA*/null", data)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(page, encoding="utf-8")
    return out
