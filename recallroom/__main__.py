"""python -m recallroom open | act | log | handoff | restore | grade | why | audit | report"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .desk import READS, ROLES, Case
from .handoff import handoff, restore
from .report import audit, explain, look_up, write_report


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m recallroom")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("open", help="start a case")
    one.add_argument("case")
    one.add_argument("--level", default="hard", choices=("easy", "medium", "hard"))
    one.add_argument("--seed", type=int, required=True)
    two = commands.add_parser("act", help="use tools as a role; one JSON object per action, as arguments or on stdin")
    two.add_argument("case")
    two.add_argument("role", choices=ROLES)
    two.add_argument("actions", nargs="*")
    three = commands.add_parser("handoff", help="print the turn this role should save to Meko")
    three.add_argument("case")
    three.add_argument("role", choices=ROLES)
    four = commands.add_parser("grade", help="grade the case from the final warehouse records")
    four.add_argument("case")
    five = commands.add_parser("why", help="explain what happened to a lot, shipment or customer")
    five.add_argument("case")
    five.add_argument("subject")
    six = commands.add_parser("report", help="write the audit page from the ledger and the Meko export")
    six.add_argument("cases", nargs="+")
    six.add_argument("--out", default="site/index.html")
    seven = commands.add_parser("restore", help="rebuild a lost ledger from the case's turns in Meko (meko.json)")
    seven.add_argument("case")
    eight = commands.add_parser("audit", help="print a plain-text audit report of the case")
    eight.add_argument("case")
    nine = commands.add_parser("log", help="print every look-up so far in plain words, with its number, so nobody repeats one")
    nine.add_argument("case")
    args = parser.parse_args()

    if args.command == "open":
        task = Case.open(args.case, args.level, args.seed).task
        print(json.dumps({"instruction": task["instruction"], "rules": task["rules"]}, indent=1))
    elif args.command == "act":
        case = Case(args.case)
        for line in args.actions or sys.stdin.read().splitlines():
            if line.strip():
                a = json.loads(line)
                entry = case.act(args.role, a["tool"], a.get("arguments"), a.get("because", ""), a.get("evidence"))
                print(entry["n"], json.dumps(entry["answer"]["result"] if entry["answer"]["ok"] else entry["answer"]))
    elif args.command == "log":
        for e in Case(args.case).entries:
            if e["tool"] in READS and e["answer"]["ok"]:
                print(e["n"], e["role"], look_up(e))
    elif args.command == "handoff":
        print(json.dumps(handoff(Case(args.case), args.role), indent=1))
    elif args.command == "restore":
        exported = json.loads((Path(args.case) / "meko.json").read_text(encoding="utf-8"))
        print(f"{len(restore(args.case, exported).entries)} steps rebuilt from Meko, and every seal matches")
    elif args.command == "audit":
        print(audit(args.case), end="")
    elif args.command == "grade":
        print(json.dumps(Case(args.case).grade(), indent=1))
    elif args.command == "why":
        print(explain(Case(args.case), args.subject))
    else:
        print(write_report(args.cases, args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
