"""One recording, two computers — the helping computer's side: a part sent from the other computer is
picked up by itself, transcribed here, and only its transcript goes back (encrypted). It never becomes a
session or a queue entry here, and the copy of the recording is removed. A part called off before it
starts is dropped. The speech engine is replaced by made-up words. Made-up data only."""
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import H


def script(app, root, V, h):
    errors = []
    root.report_callback_exception = lambda *a: errors.append("".join(__import__("traceback").format_exception(*a)))
    ss = h.ss
    seen = []

    def fake_transcribe(path, cfg, token, progress, extra=None):
        seen.append({"clip": cfg.get("clip"), "voices": cfg.get("want_voices"), "max": cfg.get("max_speakers"),
                     "exists": os.path.exists(path)})
        progress("Transcribing…", 60)
        if extra is not None:
            extra["voices"] = {"SPEAKER_00": [0.1, 0.2]}
        a = cfg["clip"][0]
        return ([{"start": a + 1, "end": a + 2, "speaker": "SPEAKER_00", "text": "hello",
                  "words": [{"word": "hello", "start": a + 1, "end": a + 2, "speaker": "SPEAKER_00"}]}],
                60.0, True, True)
    ss.transcribe = fake_transcribe

    app.remote_tick(); h.pump(root, 1)
    conf = ss.load_config()
    me, rr = ss.computer_id(conf), ss.remote_root(conf)
    audio = os.path.join(tempfile.mkdtemp(), "rec.m4a")
    with open(audio, "wb") as f:
        f.write(os.urandom(50_000))
    host = {"id": me, "computer": "this one"}
    job = ss.remote_send_part(V, rr, "jakehome-abc123", host, audio, (1770.0, 3605.0),
                              {"language": "en", "max_speakers": 3})
    sessions_before = len(os.listdir(V.sessions_dir)) if os.path.isdir(V.sessions_dir) else 0

    def status():
        return (ss.remote_status(V, rr, job["id"]) or {}).get("status")
    for _ in range(6):
        app.remote_tick()
        if h.pump(root, 3, until=lambda: status() == "partdone"):
            break
    h.ok("a part sent from the other computer is done here by itself", status() == "partdone", status())
    h.ok("…only that part, with the sender's speaker settings, asking for voiceprints",
         seen and seen[0]["clip"] == [1770.0, 3605.0] and seen[0]["voices"] and seen[0]["max"] == 3, seen)
    res = ss.remote_part_result(V, rr, job["id"])
    h.ok("its transcript goes back encrypted, with the voiceprints",
         res and res["segments"][0]["start"] == 1771.0 and res["voices"] == {"SPEAKER_00": [0.1, 0.2]}, res)
    with open(os.path.join(rr, "results", job["id"] + ".res"), "rb") as f:
        h.ok("…and nothing readable is in the shared folder", b"hello" not in f.read())
    h.ok("it isn't a queue entry here", not any(it.get("remote_job") == job["id"] for it in app._q()["items"]))
    h.ok("…nor a session", (len(os.listdir(V.sessions_dir)) if os.path.isdir(V.sessions_dir) else 0)
         == sessions_before)
    h.ok("the copy of the recording is removed (here and in the shared folder)",
         not os.listdir(os.path.join(ss.LOCAL_DIR, "remote-audio")) and
         not os.path.exists(os.path.join(rr, "jobs", job["id"] + ".audio")))

    # called off before it could start: dropped, never transcribed
    seen.clear()
    app.busy = True                                      # this computer is busy with something else
    job2 = ss.remote_send_part(V, rr, "jakehome-abc123", host, audio, (100.0, 900.0), {})
    app.remote_tick(); h.pump(root, 3, until=lambda: job2["id"] in app._rem().get("parts", {}))
    h.ok("a part that arrives while this computer is busy waits", job2["id"] in app._rem().get("parts", {})
         and not seen)
    ss.remote_cancel(rr, job2["id"])
    app.remote_tick(); h.pump(root, 3, until=lambda: job2["id"] not in app._rem().get("parts", {}))
    app.busy = False
    h.pump(root, 6)
    h.ok("…and if it's called off meanwhile, it's dropped without being transcribed",
         job2["id"] not in app._rem().get("parts", {}) and not seen, seen)
    h.ok("no errors", not errors, errors[-1:] if errors else "")


H.start(script)
