"""Build 2026.12.08.1 look-and-feel fixes: dashboard ⋯ menus, one refresh button on Progress & risk,
captions that wrap inside their panel, and dates shown in the chosen format."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import H


def script(app, root, V, h):
    h.ss.set_date_format("us")
    cid = V.save_client({"code": "AB1", "names_to_hide": "", "names_format": 2})
    V.save_session({"meta": {"client_id": cid, "session_date": "2026-11-20", "session_number": "1", "kind": "progress",
                             "created": "x", "needs_review": True}, "note": "Patient discussed sleep.",
                    "transcript": "[00:01] Clinician: hi\n[00:02] Patient: hi"})
    app.refresh_clients(); app.show_home(); h.pump(root, 1.5)
    t = h.texts(root)
    h.ok("dashboard rows have no Hide / ✕ buttons", not any(str(b.cget("text")) in ("Hide", "✕", "Hide list")
                                                          for b in h.widgets(root, "TButton") if b.winfo_ismapped()))
    item = h.action(root, "Hide (Unhide brings it back)")
    h.ok("item ⋯ menu has Hide", item is not None)
    item.invoke(); h.pump(root, 1)
    h.ok("hiding from the menu works", "1 hidden" in h.texts(root) or "Unhide dismissed (1)" in h.texts(root),
         h.texts(root)[:300])
    h.ok("dashboard dates use the chosen format", "2026-11-20" not in t and "11/20/2026" in t)
    app.open_client(cid, select="insights"); h.pump(root, 2)
    refresh = [b for b in h.widgets(root, "TButton") if "Refresh" in str(b.cget("text")) and b.winfo_ismapped()]
    h.ok("one refresh button on Progress & risk", len(refresh) == 1 and "Refresh all" in str(refresh[0].cget("text")),
         [str(b.cget("text")) for b in refresh])
    h.pump(root, 1.5)
    clipped = []
    for w in h.widgets(root, "TLabel"):
        try:
            wl = int(str(w.cget("wraplength")) or 0)
        except Exception:
            continue
        if wl > 0 and w.winfo_ismapped() and w.winfo_width() > 50 and wl > w.winfo_width() + h.ss.__dict__.get("_unused", 8):
            par = w.nametowidget(w.winfo_parent())
            if w.winfo_rootx() + w.winfo_reqwidth() > par.winfo_rootx() + par.winfo_width() + 4:
                clipped.append(str(w.cget("text"))[:40])
    h.ok("no caption wraps wider than its panel", not clipped, clipped)
    h.ok("session list shows the chosen date format", "11/20/2026" in h.texts(root))


H.start(script)
