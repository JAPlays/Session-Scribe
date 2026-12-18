"""Sharing the recording queue between two computers ("Run on: Both computers").
Runs two copies of the app on one shared data folder: this one (the sender) and a worker started in
the background. Each copy's speech engine is faked (a few seconds per recording).

    python tests/test_split_queue.py          # starts the worker itself
"""
import os, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import H

ROLE = os.environ.get("SPLIT_ROLE", "main")
DATA = os.environ.get("SPLIT_DATA") or tempfile.mkdtemp()
TX_SECS = float(os.environ.get("SPLIT_TX", "6"))
LOG = os.path.join(DATA, f"split-{ROLE}.log")


def fake_engine(ss, who):
    def transcribe(path, cfg, token, progress):
        t0 = time.time()
        tag = open(path, "rb").read(20)[4:17].decode(errors="replace")     # "AA-2026-12-01"
        with open(LOG, "a") as f:
            f.write(f"start {tag} {t0:.2f}\n")
        while time.time() - t0 < TX_SECS:
            progress("transcribing (test)", (time.time() - t0) / TX_SECS * 100)
            time.sleep(0.2)
        segs = [{"start": i * 4.0, "end": i * 4.0 + 3, "speaker": f"SPEAKER_0{i % 2}", "words": [],
                 "text": ("How was your week?" if i % 2 == 0 else "It was hard, I didn't sleep much.")}
                for i in range(8)]
        with open(LOG, "a") as f:
            f.write(f"end {tag} {time.time():.2f}\n")
        return segs, 32.0, True, True
    ss.transcribe = transcribe


def worker(app, root, V, h):
    fake_engine(h.ss, "worker")
    open(os.path.join(DATA, "worker-ready"), "w").write("1")
    h.pump(root, 400, lambda: os.path.exists(os.path.join(DATA, "main-done")))
    h.ok("worker ran", True)


def main(app, root, V, h):
    fake_engine(h.ss, "main")
    ss = h.ss
    env = dict(os.environ, SPLIT_ROLE="worker", SPLIT_DATA=DATA)
    wk = subprocess.Popen(["xvfb-run", "-a", sys.executable, os.path.abspath(__file__)], env=env,
                          stdout=open(os.path.join(DATA, "worker-out.txt"), "w"), stderr=subprocess.STDOUT)
    try:
        h.pump(root, 120, lambda: os.path.exists(os.path.join(DATA, "worker-ready")))
        # patients: AA has two sessions (must stay in order); BB, CC, DD one or two each
        ids = {c: V.save_client({"code": c, "names_to_hide": "", "names_format": 2}) for c in ("AA", "BB", "CC", "DD")}
        plan = [("AA", "2026-12-01", "1"), ("AA", "2026-12-08", "2"), ("BB", "2026-12-02", "1"),
                ("CC", "2026-12-03", "1"), ("DD", "2026-12-04", "1"), ("BB", "2026-12-09", "2")]
        rec = tempfile.mkdtemp()
        Q = app._q()
        for code, day, num in plan:
            p = os.path.join(rec, f"{code}-{day}.wav")
            open(p, "wb").write(b"RIFF" + f"{code}-{day}".encode() + os.urandom(2000))
            Q["seq"] += 1
            Q["items"].append({"seq": Q["seq"], "path": p, "client_id": ids[code], "date": day, "number": num,
                               "kind": "progress", "observations": "", "status": "waiting", "error": "",
                               "number_manual": True, "kind_manual": True})
        Q["write"] = False                              # transcripts only: keeps the test about the sharing
        app.refresh_clients()
        # wait until this copy sees the worker as open and able to transcribe
        h.pump(root, 150, lambda: any(x.get("online") and x.get("can_transcribe") for x in app._rem()["hosts"]))
        hosts = app._rem()["hosts"]
        h.ok("the other computer is seen", hosts and hosts[0].get("can_transcribe"), hosts)
        hid = hosts[0]["id"]
        app.open_queue(); h.pump(root, 1)
        choices = app.run_on_choices(both=True)
        h.ok("Run on offers Both computers", any(v == "both:" + hid for v in choices.values()), list(choices))
        label = next(k for k, v in choices.items() if v == "both:" + hid)
        cb = next(w for w in h.widgets(app.queue_win["win"], "TCombobox") if label in list(w.cget("values")))
        cb.set(label); cb.event_generate("<<ComboboxSelected>>"); h.pump(root, 0.5)
        h.ok("Start button says both computers", h.button(app.queue_win["win"], "Start on both computers") is not None)
        t0 = time.time()
        app.queue_start()
        h.ok("sharing is on", bool(Q.get("split")), Q.get("split"))
        h.pump(root, 300, lambda: all(it["status"] in ("done", "transcribed", "failed") for it in Q["items"]))
        took = time.time() - t0
        st = [(it["date"], it["status"], it.get("remote_to") or "here", it.get("error")) for it in Q["items"]]
        h.ok("every recording finished", all(it["status"] in ("done", "transcribed") for it in Q["items"]), st)
        there = [it for it in Q["items"] if it.get("remote_name")]
        here = [it for it in Q["items"] if not it.get("remote_name")]
        h.ok("both computers did some", there and here, st)
        h.ok("finished sooner than one computer alone", took < len(plan) * TX_SECS, f"{took:.0f}s")
        # each patient's sessions in order: session 2's transcription started after session 1's ended
        ev = {}
        for fn in ("split-main.log", "split-worker.log"):
            pth = os.path.join(DATA, fn)
            for line in (open(pth).read().splitlines() if os.path.exists(pth) else []):
                kind, name, t = line.split()
                ev.setdefault(name, {})[kind] = float(t)
        def at(code, day, k):
            return ev.get(f"{code}-{day}", {}).get(k)
        ok_order = True
        for code, d1, d2 in (("AA", "2026-12-01", "2026-12-08"), ("BB", "2026-12-02", "2026-12-09")):
            e1, s2 = at(code, d1, "end"), at(code, d2, "start")
            ok_order &= e1 is not None and s2 is not None and s2 >= e1
        h.ok("each patient's sessions stayed in order", ok_order, ev)
        sessions = sum(len(V.sessions_for(c)) for c in ids.values())
        h.ok("all six sessions are in the vault here", sessions == 6, sessions)
        print(f"  (took {took:.0f}s; {len(there)} on the other computer, {len(here)} here)")
    finally:
        open(os.path.join(DATA, "main-done"), "w").write("1")
        try:
            wk.wait(60)
        except Exception:
            wk.kill()


if __name__ == "__main__":
    H.start(worker if ROLE == "worker" else main, data_dir=DATA)
