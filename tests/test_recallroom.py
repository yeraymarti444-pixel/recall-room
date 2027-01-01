import json
import shutil

import pytest

from recallroom.desk import Case
from recallroom.handoff import restore
from recallroom.report import audit, compare, explain, summary

RUNS = [f"runs/case-{n}" for n in (1, 2, 3, 4, 5, 6)]


@pytest.fixture
def case(tmp_path):
    return Case.open(tmp_path / "case", "hard", 2)


@pytest.mark.parametrize("run", RUNS)
def test_saved_runs_replay_to_a_pass_and_agree_with_meko(run):
    s = summary(run)
    assert s["grade"]["passed"] and s["differences"] == [] and len(s["decisions"]) >= 17


def test_a_role_cannot_use_another_roles_tools(case):
    entry = case.act("scout", "hold_lot", {"lot_id": "L-3380", "recall_id": "RC-NOW"}, "It looks affected to me", [1])
    assert entry["blocked"] and "may not use" in entry["answer"]["error"]


def test_a_change_needs_a_reason_and_evidence_about_that_lot(case):
    case.act("warden", "get_lot", {"lot_id": "L-3380"})
    hold = ("warden", "hold_lot", {"lot_id": "L-7178", "recall_id": "RC-NOW"})
    assert "reason" in case.act(*hold, "because", [1])["answer"]["error"]
    assert "evidence must be" in case.act(*hold, "It is the recalled product")["answer"]["error"]
    assert "evidence must be" in case.act(*hold, "It is the recalled product", [99])["answer"]["error"]
    assert "none of that evidence mentions L-7178" in case.act(*hold, "It is the recalled product", [1])["answer"]["error"]
    assert not [r for r in case.env.world.state()["lots"] if r["held_for"] == "RC-NOW"]
    seen = case.act("warden", "get_lot", {"lot_id": "L-7178"})["n"]
    assert case.act(*hold, "It is the recalled product", [seen])["answer"]["ok"]


def test_a_case_can_stop_and_resume(case):
    n = case.act("warden", "get_lot", {"lot_id": "L-7178"})["n"]
    case.act("warden", "hold_lot", {"lot_id": "L-7178", "recall_id": "RC-NOW"}, "It is the recalled product", [n])
    again = Case(case.folder)
    assert again.env.world.state() == case.env.world.state() and again.entries == case.entries


def test_an_edited_ledger_is_refused(tmp_path):
    shutil.copytree(RUNS[0], tmp_path / "copy")
    path = tmp_path / "copy/ledger.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    rows[37]["because"] = "Nobody told us."
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    with pytest.raises(ValueError, match="entry 38"):
        Case(tmp_path / "copy")


def test_a_changed_meko_trace_is_reported():
    case = Case(RUNS[0])
    export = json.loads(open(RUNS[0] + "/meko.json").read())
    export["messages"][1]["output"] = export["messages"][1]["output"].replace("a note never exempts a lot", "all fine")
    assert compare(case, export) == ["decision 38: Meko's wording does not match the ledger"]
    del export["messages"][3]
    assert "decision 71: missing from Meko" in compare(case, export)


def test_a_lost_ledger_comes_back_from_meko(tmp_path):
    (tmp_path / "case.json").write_text(json.dumps({"level": "hard", "seed": 23}))
    export = json.loads(open(RUNS[4] + "/meko.json").read())
    half = {**export, "messages": export["messages"][:2]}
    assert len(restore(tmp_path, half).entries) == 31
    assert (tmp_path / "ledger.jsonl").read_text().splitlines() == open(RUNS[4] + "/ledger.jsonl").read().splitlines()[:31]
    with pytest.raises(ValueError, match="still has its ledger"):
        restore(tmp_path, half)


def test_a_changed_or_partial_trace_is_not_restored(tmp_path):
    (tmp_path / "case.json").write_text(json.dumps({"level": "hard", "seed": 23}))
    export = json.loads(open(RUNS[4] + "/meko.json").read())
    with pytest.raises(ValueError, match="every step"):
        restore(tmp_path, {"messages": export["messages"][1:]})
    export["messages"][1]["output"] = export["messages"][1]["output"].replace("never exempts", "sometimes exempts")
    with pytest.raises(ValueError, match="seals"):
        restore(tmp_path, export)
    assert not (tmp_path / "ledger.jsonl").exists()


def test_the_audit_report_lists_every_decision():
    text = audit(RUNS[4])
    assert "rebuilt from Meko" in text and "Differences between Meko and the ledger: 0" in text and text.count("Look-ups ") == 17


def test_why_names_the_reason_the_trail_and_the_evidence():
    text = explain(Case(RUNS[1]), "L-5510")
    assert "L-2618 > L-5977 > L-5510" in text and "repacked from L-5977" in text and "Look-up 14" in text
    assert explain(Case(RUNS[1]), "L-1") == "No decision names L-1."
