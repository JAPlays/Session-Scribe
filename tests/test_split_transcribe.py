"""One recording, two computers: the recording is split by each computer's speed, the other computer's
part comes back through the handoff folder, and the two parts become one transcript with the same
speaker names throughout. If the other computer never takes its part, this computer does it. No app
window and no speech engine: transcription is replaced by made-up words. Made-up data only."""
import os, sys, tempfile, threading, time, json

os.environ["HOME"] = tempfile.mkdtemp()
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
os.environ["APPDATA"] = tempfile.mkdtemp()
import importlib.util
APPFILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "session_scribe.py")
spec = importlib.util.spec_from_file_location("ss", APPFILE)
ss = importlib.util.module_from_spec(spec); sys.modules["ss"] = ss; spec.loader.exec_module(ss)
from cryptography.fernet import Fernet

PASSED, FAILED = [], []


def ok(name, cond, extra=""):
    (PASSED if cond else FAILED).append(name)
    print(("  PASS " if cond else "  FAIL ") + name + ("" if cond else f"   [{str(extra)[:300]}]"), flush=True)


# ---- a made-up hour: two people taking turns every 7 s, one word a second -------------------------
DUR = 3600.0
WHO = lambda t: "Counselor" if int(t // 7) % 2 == 0 else "Client"


def fake_part(clip, labels):
    """What a computer would hear in clip=[a, b]: words with times; speakers named by `labels`."""
    a, b = clip
    segs, t = [], float(int(a) + 1)
    while t < min(b, DUR) - 1:
        seg_end = min(t + 7 - (t % 7), min(b, DUR) - 1)
        words = []
        while t < seg_end:
            words.append({"word": f"w{int(t)}", "start": t, "end": t + 0.6, "speaker": labels[WHO(t)]})
            t += 1.0
        if words:
            segs.append({"start": words[0]["start"], "end": words[-1]["end"], "speaker": words[0]["speaker"],
                         "text": " ".join(w["word"] for w in words), "words": words})
        t = max(t, seg_end)
    return segs


def check_transcript(segs, name):
    words = [w for s in segs for w in s["words"]]
    times = [w["start"] for w in words]
    ok(f"{name}: every second of the hour is there exactly once",
       times == sorted(set(times)) and times == [float(x) for x in range(1, int(DUR) - 1)],
       (len(times), times[:3], times[-3:]))
    a_names = {WHO(w["start"]): w["speaker"] for w in words if w["start"] < 1000}
    wrong = [w for w in words if w["speaker"] != a_names[WHO(w["start"])]]
    ok(f"{name}: the same person has the same speaker name in both halves", not wrong, wrong[:3])


# ---- the plan ------------------------------------------------------------------------------------
fast = {"fixed": 21, "per_min": 6.9}            # a computer with a graphics card
slow = {"fixed": 47, "per_min": 36.4}           # a laptop's processor
p = ss.split_plan(DUR, slow, slow, 60)
ok("two equal computers split an hour about in half", p and 1700 < p["cut"] < 1900, p)
ok("…and finish in a bit over half the time", p and p["together"] < 0.56 * p["alone"], p)
p = ss.split_plan(DUR, slow, fast, 60)
ok("a slow computer gives a much faster one most of the hour", p and p["cut"] < 900, p)
p2 = ss.split_plan(DUR, fast, slow, 60)
ok("a fast computer keeps most of it, or doesn't split at all", p2 is None or p2["cut"] > 2700, p2)
ok("a short recording isn't split", ss.split_plan(8 * 60, slow, slow, 60) is None)
ok("an unknown speed isn't split", ss.split_plan(DUR, slow, {}, 60) is None)

# ---- joining two parts whose computers named the speakers the opposite way round -------------------
cut = 1800.0
A = fake_part([0, cut + 30], {"Counselor": "SPEAKER_00", "Client": "SPEAKER_01"})
B = fake_part([cut - 30, DUR + 5], {"Counselor": "SPEAKER_01", "Client": "SPEAKER_00"})
check_transcript(ss.split_join(A, B, cut), "joined")
turns = ss.words_to_turns(ss.split_join(A, B, cut), smooth=False)
ok("…and turns still alternate between the two people", len({t["speaker"] for t in turns}) == 2 and
   all(x["speaker"] != y["speaker"] for x, y in zip(turns, turns[1:])))
# one person talks all through the shared stretch: the other is matched by voiceprint, or by elimination
mono = lambda t: "Counselor" if cut - 40 < t < cut + 40 else WHO_SAVE(t)
WHO_SAVE = WHO
WHO = mono
A = fake_part([0, cut + 30], {"Counselor": "SPEAKER_00", "Client": "SPEAKER_01"})
B = fake_part([cut - 30, DUR + 5], {"Counselor": "SPEAKER_01", "Client": "SPEAKER_00"})
m = ss.split_speaker_map(A, B, cut - 27, cut + 27)
ok("a speaker silent in the shared stretch is matched by elimination", m == {"SPEAKER_01": "SPEAKER_00",
                                                                           "SPEAKER_00": "SPEAKER_01"}, m)
m = ss.split_speaker_map(A, B, cut - 27, cut + 27, {"SPEAKER_00": [1, 0, 0], "SPEAKER_01": [0, 1, 0]},
                         {"SPEAKER_01": [0.9, 0.1, 0], "SPEAKER_00": [0.1, 0.9, 0]})
ok("…or by voiceprint", m == {"SPEAKER_01": "SPEAKER_00", "SPEAKER_00": "SPEAKER_01"}, m)
WHO = WHO_SAVE


# ---- the whole round trip, with a pretend other computer ------------------------------------------
class FakeVault:
    def __init__(self, key):
        self.fernet = Fernet(key)

    def _atomic_write(self, path, data):
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path)


key = Fernet.generate_key()
here, there = FakeVault(key), FakeVault(key)
root = tempfile.mkdtemp()
audio = os.path.join(tempfile.mkdtemp(), "session.m4a")
with open(audio, "wb") as f:
    f.write(os.urandom(200_000))
ss.audio_seconds = lambda p: DUR
ss.tx_speed = lambda model, device=None: slow
calls = []


def fake_transcribe(path, cfg, token, progress, extra=None):
    clip = cfg.get("clip") or [0, DUR]
    calls.append(tuple(clip))
    progress("Transcribing…", 50)
    if extra is not None:
        extra["voices"] = None
    return fake_part(clip, {"Counselor": "SPEAKER_00", "Client": "SPEAKER_01"}), clip[1] - clip[0], True, True
ss.transcribe = fake_transcribe


def other_computer(mode):
    """mode: 'help' — does its part; 'away' — never picks it up."""
    if mode == "away":
        return
    while True:
        jobs = ss.remote_jobs(there, root)
        if jobs:
            break
        time.sleep(0.05)
    j = jobs[0]
    ok("the other computer gets a part job without patient details",
       j.get("part") and not any(k in j for k in ("client_id", "date", "number", "observations")), j)
    ok("…for the second part, overlapping the first", abs(j["clip"][0] - (cut_seen[0] - 30)) < 1, j["clip"])
    got = ss.remote_fetch_audio(there, root, j, tempfile.mkdtemp())
    with open(got, "rb") as f1, open(audio, "rb") as f2:
        ok("…and the recording arrives intact", f1.read() == f2.read())
    ss.remote_set_status(there, root, j["id"], "transcribing", pct=40)
    segs = fake_part(j["clip"], {"Counselor": "SPEAKER_01", "Client": "SPEAKER_00"})   # names swapped there
    ss.remote_write_part(there, root, j["id"], {"segments": segs, "diarized": True, "aligned": True, "voices": None})
    ss.remote_set_status(there, root, j["id"], "partdone")


cut_seen = [ss.split_plan(DUR, slow, slow, ss.split_sync_secs(audio))["cut"]]
share = {"vault": here, "root": root, "me": "jakehome-aaa", "host": {"id": "JWLenovo-bbb", "computer": "JWLenovo",
                                                                     "speed": slow}}
msgs = []
th = threading.Thread(target=other_computer, args=("help",), daemon=True); th.start()
segs, dur, diar, aligned = ss.transcribe_shared(audio, {}, "tok", lambda t, p=None: msgs.append((t, p)), share)
th.join(5)
ok("this computer transcribed only the first part", calls == [(0.0, cut_seen[0] + 30)], calls)
check_transcript(segs, "shared")
ok("progress named the other computer", any("JWLenovo" in t for t, _ in msgs), msgs[-3:])
ok("the handoff folder is tidied afterwards", not any(os.listdir(os.path.join(root, d))
                                                       for d in ("jobs", "status", "results")
                                                       if os.path.isdir(os.path.join(root, d))))

# the other computer is closed: after waiting, this computer does the second part itself
calls.clear()
ss.SPLIT_START_WAIT = 1
segs, *_ = ss.transcribe_shared(audio, {}, "tok", lambda t, p=None: None, share)
ok("when the other computer never starts, both parts are done here", len(calls) == 2 and calls[1][0] < calls[0][1],
   calls)
check_transcript(segs, "fallback")
ok("…and its part is called off", all(ss.remote_cancelled(root, j["id"]) or not os.path.exists(
    os.path.join(root, "jobs", j["id"] + ".audio")) for j in ss.remote_jobs(here, root)))

# no partner, or splitting not worth it: the plain transcription
calls.clear()
ss.transcribe_shared(audio, {}, "tok", lambda t, p=None: None, None)
ok("with no other computer, the whole recording is done here", calls == [(0, DUR)], calls)

print(f"\n{len(PASSED)}/{len(PASSED) + len(FAILED)} checks passed")
sys.exit(1 if FAILED else 0)
