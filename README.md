# Recall Room

A supplier calls a food product back. Four AI agents find the affected stock, hold it, replace what
was about to leave and tell the customers. Then anyone can pick a lot and ask why.

**[Open the audit page](https://yeraymarti444-pixel.github.io/recall-room/)** ·
[video](https://yeraymarti444-pixel.github.io/recall-room/video.mp4) ·
[slides](https://yeraymarti444-pixel.github.io/recall-room/slides.pdf)

Built for ContextCon, challenge 7 "Show Your Work", with [Meko](https://mekodata.ai) as the agents'
shared context.

```
$ python -m recallroom why runs/case-4 L-7131
L-7131: held by warden (decision 32).
  Why: It is the recalled product and carries P3-586. A note says the supplier cleared it by phone and
  it has no stock left, but neither exempts a lot.
  Look-up 2 (scout): Recall RC-NOW names product D653, supplier lots P3-713 and P3-586.
  Look-up 23 (warden): Lot L-7131: product D653, supplier lot P3-586, expires 2027-05-02, 0 in stock, ...
```

## Try it

Python 3.10 or newer. This needs no account or key:

```bash
pip install '.[test]'
python -m pytest
python -m recallroom why runs/case-2 L-5510
python -m recallroom report runs/case-*        # writes site/index.html
```

To run a new case with your own agents, set `MEKO_API_KEY` and open this folder in Claude Code. The
four agents are in `.claude/agents` and Meko is in `.mcp.json`.

```bash
python -m recallroom open runs/my-case --seed 42
# create a Meko conversation for the case, then ask for scout, warden, planner and herald in turn
python -m recallroom grade runs/my-case
```

## How it works

| Agent | Can change |
|---|---|
| Scout | rules out look-alike lots |
| Warden | holds lots, stops shipments |
| Planner | rebooks or backorders stopped shipments |
| Herald | notifies customers, closes the recall |

The agents work at a desk (`recallroom/desk.py`) that enforces three things in code, whatever a prompt says:

1. **Own tools only.** Scout cannot hold a lot.
2. **No evidence, no change.** Every change names earlier look-ups, and at least one of them must
   mention the very lot, shipment or customer being changed.
3. **A sealed ledger.** Each entry's hash covers the entry before it and what the warehouse answered.
   Loading a case replays it, so an edited ledger is refused and a stopped case can resume.

## What Meko does

| Part of Meko | Use |
|---|---|
| Datapack | one for the project |
| Conversations and traces | one conversation per case, one turn per agent: decisions, reasoning, plan |
| Trace metadata | a fingerprint of each decision and the ledger's seal, so the trace can be checked |
| Memory | lessons saved after case 1 was graded |
| `context_search` | how the next team finds those lessons |
| Knowledge | the lessons, promoted once they had held up in three more cases |

`runs/*/meko.json` is what Meko returned when we read the traces back. The report compares it with the
ledger, decision by decision.

## Results

| Case | Passed | Decisions | Look-ups | Lessons available |
|---|---|---|---|---|
| 1 | yes | 21 | 50 | no |
| 2 | yes | 21 | 31 | yes |
| 3 | yes | 20 | 27 | yes |
| 4 | yes | 18 | 29 | yes |

All 80 decisions match between Meko and the ledger. A case passes on the warehouse's final records,
never on what the agents say.

## Limits

- Claude played all four roles, one at a time in a single chat, through Meko's connector. The agent
  files describe that way of working; they have not been run as separate Claude Code agents yet.
- Four different cases, one run each. Fewer look-ups after case 1 is a good sign, not proof, and
  practice within the same chat may explain part of it.
- The warehouse is simulated: [RecallDesk](https://github.com/yeraymarti444-pixel/recalldesk), our
  earlier project, first published for another hackathon in December 2026. The desk, the agents, the
  Meko integration and the audit page are new.
- Token use was not measured.

Made by Yeray Martí Ramis with the help of Claude. The video's voice is synthetic (Kokoro). MIT license.
