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
| Trace metadata | a fingerprint of each decision, the seal, and since case 5 every step, so a case can be checked and rebuilt |
| Memory | lessons saved after case 1 was graded |
| `context_search` | how the next team finds those lessons |
| Knowledge | the lessons, promoted once they had held up in three more cases |
| Self-learning | finding searches with weak answers, fixing them and replaying them |
| Artifacts | the audit report of case 5 |

`runs/*/meko.json` is what Meko returned when we read the traces back. The report compares it with the
ledger, decision by decision.

## Four separate agents

One Claude chat played every role in cases 1 to 5. In case 6, four separate Claude agents took the roles,
one after another. Each started with an empty context, its file from `.claude/agents` and the warehouse's
rules, and was told not to open the rest of the repository. They shared only the desk's look-ups
(`python -m recallroom log CASE`) and what was saved in Meko. None of their steps was refused, and the case passed.

## A lost case comes back from Meko

In case 5 we deleted the ledger on purpose after Warden had finished. Each turn in Meko also holds the
steps behind it, so `restore` replays them and refuses the result unless every seal comes out the same.
All 31 steps came back byte for byte, and Planner and Herald finished the case.

```bash
python -m recallroom restore runs/my-case      # needs case.json and meko.json, and no ledger.jsonl
python -m recallroom audit runs/case-5         # the audit report we keep in Meko as an artifact
```

## What Meko's self-learning report taught us

Before case 5, `selflearning_status` rated none of our searches as a strong match: the lessons were there,
but hard to find. We added two clearer lessons and replayed the same five searches with `selflearning_verify`.

| Search | Before | After |
|---|---|---|
| lessons for tracing affected lots in a food recall | 0.67 | 0.87 |
| lessons for tracing affected lots and reusing look-ups in a food recall | 0.67 | 0.84 |
| how should Scout trace affected lots through repacks and check look-alikes | 0.62 | 0.73 |
| lessons for tracing affected lots | 0.46 | 0.65 |
| which look-ups can later roles reuse instead of repeating | 0.49 | 0.61 |

The first two are now strong matches, the others partial. We wrote the lessons after seeing the searches,
so this shows the fix worked for them, not for every question.

## Results

| Case | Passed | Decisions | Look-ups | Lessons available |
|---|---|---|---|---|
| 1 | yes | 21 | 50 | no |
| 2 | yes | 21 | 31 | yes |
| 3 | yes | 20 | 27 | yes |
| 4 | yes | 18 | 29 | yes |
| 5 | yes | 17 | 25 | yes |
| 6, four separate agents | yes | 20 | 39 | yes |

All 117 decisions match between Meko and the ledger. A case passes on the warehouse's final records,
never on what the agents say.

## Limits

- Only case 6 was run by separate agents, and only once. They needed 39 look-ups: fewer than the 50 of
  case 1, more than the 25 to 31 of cases 2 to 5. So part of that earlier drop was probably
  practice within one chat.
- Every agent is Claude. We have not tried other models.
- The warehouse is simulated: [RecallDesk](https://github.com/yeraymarti444-pixel/recalldesk), our
  earlier project, first published for another hackathon in December 2026. The desk, the agents, the
  Meko integration and the audit page are new.
- Token use was only seen as a total in case 6: about 402,000 tokens for the four agents together, including
  everything each one loads when it starts. Cases 1 to 5 were not measured.

Made by Yeray Martí Ramis with the help of Claude. The video's voice is synthetic (Kokoro). MIT license.
