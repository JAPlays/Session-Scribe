"""Fill TheraNest from Chrome: pairing in Settings, the door only the paired extension gets through (secret,
Host, no web pages, no CORS, guessers shut out), Send to browser on a note and a plan, nothing while locked,
and the offer ending after Fill or after 2 minutes."""
import sys, os, socket, json, time, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

s_ = socket.socket(); s_.bind(("127.0.0.1", 0)); PORT = s_.getsockname()[1]; s_.close()
os.environ["SS_BRIDGE_PORT"] = str(PORT)
from harness import H

NOTE = ("Client attended a 50-minute session and discussed sleep.\n\nTherapeutic Interventions Used:\n- CBT\n- MI\n\n"
        "Planned Interventions (For future sessions):\n- Sleep log\n\n"
        "Risk Assessment:\nCounselor asked about SI/HI; patient denied both.")


def req(path, secret=None, method="GET", host=None, origin=None, body=None):
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method,
                               data=json.dumps(body).encode() if body is not None else None)
    if secret is not None:
        r.add_header("X-Session-Scribe-Token", secret)
    if host:
        r.add_header("Host", host)
    if origin:
        r.add_header("Origin", origin)
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, json.loads(resp.read() or b"{}"), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), dict(e.headers)


def script(app, root, V, h):
    ss = h.ss
    errors = []
    root.report_callback_exception = lambda *a: errors.append("".join(__import__("traceback").format_exception(*a)))
    cid = V.save_client({"code": "BF1"})
    V.save_session({"meta": {"client_id": cid, "session_date": "2026-12-01", "session_number": "4",
                             "kind": "progress", "source": "recording", "created": "x"},
                    "note": NOTE, "overview": "Overview text.", "transcript": "T: hi"})
    app.refresh_clients()

    def bg(fn, *a, **k):
        """Run a request off the Tk thread while the app keeps answering (its server is in the same process)."""
        import threading
        box = {}
        t = threading.Thread(target=lambda: box.update(r=fn(*a, **k)), daemon=True)
        t.start()
        while t.is_alive():
            h.pump(root, 0.05)
        return box["r"]

    h.ok("off to begin with, and nothing listening", not ss.load_config().get("browser_fill") and app.bridge is None)
    h.ok("no Send to browser button while it's off", (app.open_client(cid, select="day:2026-12-01"), h.pump(root, 1))
         and h.button(root, "Send to browser") is None)

    app.open_setup(); h.pump(root, 2)
    sw = app.setup_win["win"]
    bf = sw._browser_fill
    bf["var"].set(True); h.pump(root, 0.3)
    h.ok("turned on but not paired: still nothing listening", app.bridge is None and "not paired" in bf["info"].cget("text"))
    bf["new"](); h.pump(root, 0.3)
    code = bf["code"].get()
    h.ok("a pairing code is shown once, for this port", code.startswith(f"SS1-{PORT}-") and app.bridge is not None)
    secret = code.split("-", 2)[2]
    raw = open(ss.CONFIG_PATH, encoding="utf-8").read()
    h.ok("only a hash of the secret is kept in the settings", secret not in raw
         and len(json.loads(raw).get("browser_fill_hash", "")) == 64 and json.loads(raw).get("browser_fill") is True)
    sw.withdraw()

    st, d, _ = bg(req, "/v1/status")
    h.ok("no secret: refused", st == 401, (st, d))
    st, d, _ = bg(req, "/v1/status", secret="wrong")
    h.ok("wrong secret: refused", st == 401, (st, d))
    st, d, _ = bg(req, "/v1/status", secret=secret, host=f"evil.example:{PORT}")
    h.ok("another Host (DNS rebinding): refused", st == 403, (st, d))
    st, d, hd = bg(req, "/v1/status", secret=secret, origin="https://evil.example")
    h.ok("a web page's origin: refused, with no CORS headers", st == 403
         and not any(k.lower().startswith("access-control") for k in hd), (st, hd))
    st, d, hd = bg(req, "/v1/status", method="OPTIONS")
    h.ok("CORS preflight: refused", st == 403 and not any(k.lower().startswith("access-control") for k in hd))
    st, d, _ = bg(req, "/v1/status", secret=secret, origin="chrome-extension://abcdefghijklmnop")
    h.ok("the extension, paired: let in; nothing offered yet", st == 200 and d["ready"] is None and not d["locked"], d)
    st, d, _ = bg(req, "/v1/fill", secret=secret)
    h.ok("fill with nothing sent: 404", st == 404)

    # Send to browser on the saved note
    app.open_client(cid, select="day:2026-12-01"); h.pump(root, 1)
    b = h.button(root, "Send to browser")
    h.ok("the note has a Send to browser button", b is not None)
    b.invoke(); h.pump(root, 0.2)
    st, d, _ = bg(req, "/v1/status", secret=secret)
    h.ok("status names the patient code and parts, with no note text", st == 200 and d["ready"]["code"] == "BF1"
         and set(d["ready"]["parts"]) >= {"paragraph", "used", "planned", "note", "overview"}
         and "sleep" not in json.dumps(d).lower() and 100 < d["ready"]["expires_in"] <= 120, d)
    st, d, _ = bg(req, "/v1/fill", secret=secret)
    p = d.get("parts", {})
    h.ok("fill hands over the note in parts, for TheraNest's boxes", st == 200
         and p.get("paragraph", "").startswith("Client attended") and "Therapeutic" not in p.get("paragraph", "")
         and p.get("used") == "- CBT\n- MI" and p.get("planned") == "- Sleep log"
         and p.get("risk") == "Counselor asked about SI/HI; patient denied both." and p.get("overview") == "Overview text.", p)
    h.ok("an older note with no Risk Assessment section just has no 'risk' part",
         ss.note_sections("Para.\n\nTherapeutic Interventions Used:\n- CBT")[3] == ""
         and ss.note_sections("Risk assessment was completed in session.")[0] == "Risk assessment was completed in session.")

    # locked: nothing; and locking takes the offer back
    app.lock(); h.pump(root, 0.3)
    st, d, _ = bg(req, "/v1/fill", secret=secret)
    st2, d2, _ = bg(req, "/v1/status", secret=secret)
    h.ok("while locked: nothing handed over, status says locked", st == 423 and d2["locked"] and d2["ready"] is None)
    app.locked = False
    for w in root.winfo_children():          # (the lock screen)
        if w.winfo_manager() == "place":
            w.destroy()
    h.pump(root, 0.2)
    st, d, _ = bg(req, "/v1/fill", secret=secret)
    h.ok("after unlocking, the earlier offer is gone (send it again)", st == 404, (st, d))

    # Done ends the offer; the app says so
    app.send_to_browser("BF1", "Progress note", "", app.note_parts(NOTE)); h.pump(root, 0.1)
    st, d, _ = bg(req, "/v1/done", secret=secret, method="POST", body={"boxes": 3})
    h.pump(root, 0.3)
    st2, d2, _ = bg(req, "/v1/fill", secret=secret)
    h.ok("after Fill, it's no longer offered, and the app says how many boxes", st == 200 and st2 == 404
         and "3 TheraNest boxes" in str(app.status.cget("text")), app.status.cget("text"))

    # 2 minutes
    app.bridge.arm("BF1", "Progress note", "", {"note": NOTE}, secs=0.5)
    time.sleep(0.6)
    st, d, _ = bg(req, "/v1/fill", secret=secret)
    h.ok("an offer ends by itself", st == 404)

    # plan
    V.save_client(dict(V.load_client(cid), treatment_plans=[{"version": 1, "created": "2026-11-01T10:00:00",
                                                             "text": "Goal 1: Sleep better"}]))
    app.refresh_clients(); app.open_client(cid, select="plan"); h.pump(root, 1)
    b = h.button(root, "Send to browser")
    if b is not None:
        b.invoke(); h.pump(root, 0.2)
        st, d, _ = bg(req, "/v1/fill", secret=secret)
        h.ok("the treatment plan can be sent too (its 'plan' box)", st == 200 and d["parts"].get("plan", "").startswith("Goal 1")
             and d["what"] == "Treatment plan", d)
    else:
        h.ok("the treatment plan has a Send to browser button", False, h.texts(root)[:40])

    # a web page pinging the port (it can't send a secret) can't lock the extension out
    for _ in range(8):
        bg(req, "/v1/status")
    st, d, _ = bg(req, "/v1/status", secret=secret)
    h.ok("requests with no secret don't count as guesses", st == 200, (st, d))

    # guessers are shut out
    for _ in range(5):
        bg(req, "/v1/status", secret="guess")
    st, d, _ = bg(req, "/v1/status", secret=secret)
    h.ok("after 5 wrong secrets in a minute, even the right one waits", st == 429, (st, d))

    # turning it off closes the door
    sw.deiconify(); bf["var"].set(False); h.pump(root, 0.3)
    try:
        socket.create_connection(("127.0.0.1", PORT), timeout=1).close()
        closed = False
    except OSError:
        closed = True
    h.ok("turning it off stops listening", app.bridge is None and closed)
    sw.withdraw()
    h.ok("no errors", not errors, errors[-1:] if errors else "")


H.start(script)
