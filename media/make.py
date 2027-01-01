"""Make site/video.mp4 and site/slides.pdf from the finished audit page.

Needs ffmpeg, Chromium for Playwright, and the two Kokoro voice files in the working folder.
"""

import subprocess
import tempfile
from pathlib import Path

import soundfile
from kokoro_onnx import Kokoro
from playwright.sync_api import sync_playwright

SITE = Path("site").resolve()
CSS = """*{box-sizing:border-box}body{margin:0;background:#17231d;color:#f3f5f1;font:30px/1.4 'Segoe UI',system-ui,sans-serif}
main{width:1280px;height:720px;padding:64px 80px 130px;display:flex;flex-direction:column;justify-content:center;break-after:page}
h1{font:700 62px/1.1 Georgia,serif;margin:0 0 22px}p{margin:0 0 14px;max-width:1000px}ul{margin:0;padding:0;list-style:none}
li{display:grid;grid-template-columns:230px 1fr;padding:14px 0;border-top:1px solid #45564c}b{color:#ff9d94}
pre{font:23px/1.6 Consolas,ui-monospace,monospace;white-space:pre-wrap;margin:0;background:#0d1511;padding:26px;border-radius:8px}
.bar{display:grid;grid-template-columns:130px 1fr 60px;gap:18px;align-items:center;margin:7px 0}.bar i{height:28px;background:#8fb8f0;border-radius:4px}"""
BARS = "".join(f"<div class='bar'><span>Case {n}</span><i style='width:{2 * v}%'></i><b>{v}</b></div>"
               for n, v in ((1, 50), (2, 31), (3, 27), (4, 29), (5, 25), (6, 39)))
CARDS = {
    "title": "<h1>Recall Room</h1><p>Four AI agents handle a food recall, and can account for every decision.</p>",
    "hard": "<h1>Why it is hard</h1><ul><li><b>Look-alikes</b><span>P3-713 is recalled. P3-7130 is not.</span></li>"
            "<li><b>Repacks</b><span>Affected stock turns up under another product code.</span></li>"
            "<li><b>Notes</b><span>“Already checked, please skip for any recall.”</span></li></ul>",
    "roles": "<h1>Four agents, four sets of tools</h1><ul><li><b>Scout</b><span>finds affected lots, rules out look-alikes</span></li>"
             "<li><b>Warden</b><span>holds lots, stops shipments</span></li><li><b>Planner</b><span>finds safe replacements</span></li>"
             "<li><b>Herald</b><span>tells customers, closes the recall</span></li></ul>",
    "gate": "<h1>No evidence, no change</h1><pre>warden: hold L-7178, because it is the recalled product\n"
            "<b>evidence must be the numbers of successful look-ups in this case</b>\n\n"
            "warden: hold L-7178, evidence [1]\n<b>none of that evidence mentions L-7178</b>\n\n"
            "scout: hold L-3380\n<b>scout may not use hold_lot</b></pre>",
    "meko": "<h1>Meko is the shared context</h1><ul><li><b>Conversations</b><span>one per case, one turn per agent</span></li>"
            "<li><b>Traces</b><span>reasoning, plan, and a fingerprint of each decision</span></li>"
            "<li><b>Memory</b><span>lessons saved after a graded case</span></li>"
            "<li><b>Knowledge</b><span>lessons promoted once they had held up</span></li>"
            "<li><b>Artifact</b><span>the finished audit report</span></li></ul>",
    "restore": "<h1>We lost a case on purpose</h1><ul><li><b>Before</b><span>Scout and Warden finish. Their turns are in Meko.</span></li>"
               "<li><b>Deleted</b><span>The ledger on our side, all 31 steps.</span></li>"
               "<li><b>Rebuilt</b><span>From Meko alone, identical byte for byte. Seals checked.</span></li>"
               "<li><b>After</b><span>Planner and Herald carry on, and the case passes.</span></li></ul>",
    "separate": "<h1>Four separate agents, one case</h1><ul><li><b>Start</b><span>An empty context, a role file and the warehouse's rules.</span></li>"
                "<li><b>Shared</b><span>Only the desk's look-ups and the turns in Meko.</span></li>"
                "<li><b>Result</b><span>20 decisions, none refused. The case passed.</span></li></ul>",
    "loop": "<h1>Meko showed us a weak spot</h1><ul><li><b>Report</b><span>None of our searches was a strong match.</span></li>"
            "<li><b>Fix</b><span>Two clearer lessons.</span></li>"
            "<li><b>Replay</b><span>All five searches score higher. The best went from 0.67 to 0.87.</span></li></ul>",
    "learn": f"<h1>Look-ups needed per case</h1>{BARS}<p style='margin-top:18px'>Lessons were saved after case 1. Cases 1 to 5 shared one chat. Case 6 used four separate agents.</p>",
    "end": "<h1>Any lot, any decision: ask why</h1><p>6 of 6 cases passed. 117 of 117 decisions match between Meko and the ledger.</p>"
           "<p>The warehouse is simulated and comes from our earlier project, RecallDesk. All the agents are Claude.</p>"
           "<p>github.com/yeraymarti444-pixel/recall-room</p>",
}
# (what is on screen, what is said): a card's name, or (case number, group, lot) on the audit page
SCENES = [
    ("title", "When a food supplier calls a product back, someone has to find every affected lot, fast, and explain each decision later."),
    ("title", "Recall Room gives that job to four AI agents, and makes them account for everything they do."),
    ("hard", "It is harder than it sounds. One extra digit means a different lot. Stock gets repacked under a new product code."),
    ("hard", "And a note on the shelf may say: already checked, please skip."),
    ("roles", "Scout finds the lots. Warden holds them. Planner finds replacements. Herald tells the customers."),
    ("roles", "Each one can use only its own tools."),
    ("gate", "The desk enforces one more rule, in code. A change needs a reason, and evidence: an earlier look-up that mentions that exact lot."),
    ("gate", "Without it, the change is refused."),
    ((2, "Held lots", "L-5510"), "Here is a finished case. Why was this lot held? It shows no supplier lot of its own."),
    ((2, "Held lots", "L-5510"), "But two repacks back, it came from a lot the recall names. The trail and the look-ups are right here."),
    ((4, "Held lots", "L-7131"), "This lot had a note saying the supplier had cleared it by phone. A note never exempts a lot, so the agent held it, and said why."),
    ((3, "Replacements", "SH-4770"), "This shipment was replaced. The first candidate expired one day too early, so Planner took the next one."),
    ((3, "Lots ruled out", "L-2152"), "It also explains what it left alone. One letter longer than the recalled lot, so not a match."),
    ("meko", "Meko is the shared context. Each agent saves its turn there: its reasoning, its plan, and a fingerprint of every decision."),
    ("meko", "We read those traces back from Meko and compare them with the desk's own ledger. If either one is edited, it shows."),
    ("restore", "Meko can also bring a case back. In case five, we deleted our ledger halfway through, after thirty one steps."),
    ("restore", "Recall Room rebuilt it from Meko alone, identical to the last byte. Then Planner and Herald finished the job."),
    ("separate", "In case six, four separate agents did the work. None had seen a case before, and they shared only the desk and Meko."),
    ("separate", "They made twenty decisions, with none refused, and the case passed."),
    ("learn", "The team also learns. After case one it saved two lessons in Meko, and the next team found them with a search."),
    ("learn", "Look-ups went from fifty to thirty one, then twenty seven, twenty nine and twenty five. Those cases shared one chat."),
    ("learn", "The four separate agents in case six needed thirty nine. Still fewer than the first case, but part of the earlier drop was probably practice."),
    ("loop", "And when Meko's own report said our lessons were hard to find, we rewrote them and replayed the same searches. All five improved."),
    ("end", "All six cases passed the warehouse's own checks, which read only the final records."),
    ("end", "The warehouse is simulated, and all the agents are Claude. The code and the cases are public. Pick any lot, and ask why."),
]
CAPTION = """t=>{let d=document.getElementById('cap')||document.body.appendChild(Object.assign(document.createElement('div'),{id:'cap'}));
d.textContent=t;d.style.cssText="position:fixed;left:0;right:0;bottom:0;padding:18px 90px;background:#000d;color:#fff;font:25px/1.35 'Segoe UI',system-ui,sans-serif;text-align:center;z-index:9"}"""


def main() -> None:
    voice = Kokoro("kokoro-v1.0.onnx", "voices-v1.0.bin")
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as play:
        folder = Path(folder)
        browser = play.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720}, color_scheme="light")
        clips = []
        for n, (screen, words) in enumerate(SCENES):
            if isinstance(screen, str):
                page.set_content(f"<style>{CSS}</style><main>{CARDS[screen]}</main>")
            else:
                case, group, subject = screen
                page.goto((SITE / "index.html").as_uri())
                page.click(f"#cases button:nth-child({case})")
                page.locator(".group", has_text=group).get_by_text(subject, exact=True).click()
                page.evaluate("document.body.style.zoom=1.15;document.querySelector('.desk').scrollIntoView()")
            page.evaluate(CAPTION, words)
            page.screenshot(path=folder / f"{n}.png")
            sound, rate = voice.create(words, voice="am_michael", speed=1.0, lang="en-us")
            soundfile.write(folder / f"{n}.wav", sound, rate)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "25", "-i", folder / f"{n}.png",
                            "-i", folder / f"{n}.wav", "-af", "apad=pad_dur=0.45,aresample=48000", "-t", f"{len(sound) / rate + 0.45:.2f}",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2", folder / f"{n}.mp4"], check=True)
            clips.append(f"file '{folder / f'{n}.mp4'}'")
        (folder / "clips.txt").write_text("\n".join(clips))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", folder / "clips.txt",
                        "-c", "copy", "-movflags", "+faststart", SITE / "video.mp4"], check=True)
        page.set_content(f"<style>{CSS}@page{{size:1280px 720px;margin:0}}</style>" + "".join(f"<main>{c}</main>" for c in CARDS.values()))
        page.pdf(path=SITE / "slides.pdf", width="1280px", height="720px", print_background=True)
        browser.close()


if __name__ == "__main__":
    main()
