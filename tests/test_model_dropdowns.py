"""Settings › Advanced: with LM Studio, "AI model" and "Fast model" are drop-downs of the models LM Studio
has on this computer (you can still type a name). Made-up data only."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import H


def script(app, root, V, h):
    errors = []
    root.report_callback_exception = lambda *a: errors.append("".join(__import__("traceback").format_exception(*a)))
    ss = h.ss
    h.ok("the app uses LM Studio in this test", ss.ai_engine(ss.load_config()) != "builtin")
    h.ok("LM Studio's models are listed", ss.lmstudio_model_names(ss.load_config()["lmstudio_url"]) == ["mock-model"])
    h.ok("…and nothing (no wait, no error) when LM Studio isn't running",
         ss.lmstudio_model_names("http://127.0.0.1:1/v1", timeout=1) == [])

    app.open_setup(); h.pump(root, 1.2)
    win = app.setup_win["win"]
    adv = next(w for w in h.widgets(win, "TLabelframe") if str(w.cget("text")) == "Advanced settings")
    boxes = {}
    for cb in h.widgets(adv, "TCombobox"):
        var = str(cb.cget("textvariable"))
        val = root.globalgetvar(var) if var else ""
        boxes[cb] = val
    model_cb = next((cb for cb, v in boxes.items() if v == "mock-model"), None)
    h.ok("the AI model is a drop-down", model_cb is not None, boxes)
    h.ok("…listing LM Studio's models", model_cb is not None and "mock-model" in model_cb.cget("values"))
    fast_cb = next((cb for cb in boxes if cb is not model_cb and "mock-model" in cb.cget("values")), None)
    h.ok("the fast model is a drop-down of the same models", fast_cb is not None)
    h.ok("…which can still be left blank", fast_cb is not None and "" in [str(v) for v in fast_cb.cget("values")])
    h.ok("…and can still be typed in", fast_cb is not None and str(fast_cb.cget("state")) != "readonly")
    fast_cb.set("mock-model")
    h.button(win, "Save preferences").invoke(); h.pump(root, 0.6)
    h.ok("a fast model picked there is saved", ss.load_config().get("fast_model") == "mock-model",
         ss.load_config().get("fast_model"))
    win.withdraw()
    h.ok("no errors", not errors, errors[-1:] if errors else "")


H.start(script)
