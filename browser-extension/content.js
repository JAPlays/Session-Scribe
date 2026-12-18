// Session Scribe — fill TheraNest: runs in TheraNest's pages (and their editor frames). It remembers which
// box gets which part of a document (what you taught it, by right-clicking), and fills those boxes when you
// press Fill. It keeps no patient text: only where the boxes are.
(() => {
  if (window.__ssFill) return;
  window.__ssFill = true;

  let lastRightClicked = null;
  document.addEventListener("contextmenu", (e) => { lastRightClicked = editableFrom(e.target); }, true);

  // ---- where am I: the page (numbers in the address don't matter, so it works for every patient) and frame
  function norm(s) {
    return (s || "").toLowerCase()
      .replace(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/g, "*")
      .replace(/\d+/g, "*");
  }
  function pageKey() {
    let loc = location;
    try { if (window.top.location.href) loc = window.top.location; } catch (e) { /* a frame from elsewhere */ }
    return norm(loc.pathname) + (loc.hash ? norm(loc.hash.split("?")[0]) : "");
  }
  function framePath() {
    const out = [];
    let w = window;
    try {
      while (w !== w.top && w.frameElement) {
        const f = w.frameElement;
        out.unshift(f.id || f.name || f.title || ("#" + Array.from(f.ownerDocument.querySelectorAll("iframe")).indexOf(f)));
        w = w.parent;
      }
    } catch (e) { out.unshift("?"); }
    return out.join(">");
  }

  // ---- boxes
  function editableFrom(el) {
    while (el && el.nodeType === 1) {
      if (el.matches("textarea, input:not([type]), input[type=text], input[type=search]")) return el;
      if (el.isContentEditable) {
        let top = el;
        while (top.parentElement && top.parentElement.isContentEditable) top = top.parentElement;
        return top;
      }
      el = el.parentElement;
    }
    return null;
  }
  function allBoxes() {
    const out = Array.from(document.querySelectorAll("textarea, input:not([type]), input[type=text], input[type=search]"));
    for (const el of document.querySelectorAll("[contenteditable]")) {
      const e = editableFrom(el);
      if (e && !out.includes(e)) out.push(e);
    }
    if (document.body && document.body.isContentEditable && !out.includes(document.body)) out.push(document.body);
    return out;
  }
  function labelOf(el) {
    if (el.getAttribute("aria-label")) return el.getAttribute("aria-label").trim();
    if (el.id) {
      const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (l) return l.textContent.trim();
    }
    const l = el.closest("label");
    return l ? l.textContent.trim() : (el.getAttribute("placeholder") || "").trim();
  }
  // The text just before a box (a heading or caption that isn't a <label>), for finding TheraNest's boxes by
  // name. In an editor's own frame, the box is the frame: look around the frame in the page instead.
  function nearbyText(el) {
    let node = el;
    try { if (el === document.body && window.frameElement) node = window.frameElement; } catch (e) { /* elsewhere */ }
    for (let up = 0; node && up < 5; up++, node = node.parentElement) {
      for (let sib = node.previousElementSibling, n = 0; sib && n < 3; sib = sib.previousElementSibling, n++) {
        if (sib.matches("textarea, input, iframe, [contenteditable]")) break;
        const t = (sib.innerText || sib.textContent || "").trim();
        if (t && t.length <= 80) return t;
        if (t) break;
      }
    }
    return "";
  }
  function nameOf(el) { return labelOf(el) || nearbyText(el); }
  function visible(el) {
    if (el === document.body) return true;           // an editor frame's page (the frame itself is shown)
    const s = getComputedStyle(el);
    return s.display !== "none" && s.visibility !== "hidden" && el.getClientRects().length > 0;
  }

  const stableId = (id) => id && !/\d{4,}/.test(id) && !/^(ember|react|mui|ext-gen)/i.test(id);

  function describe(el) {
    return {
      frame: framePath(),
      tag: el.tagName.toLowerCase(),
      id: stableId(el.id) ? el.id : "",
      name: el.getAttribute("name") || "",
      label: labelOf(el).slice(0, 120),
      index: allBoxes().indexOf(el),
    };
  }
  function find(d) {
    if (d.frame !== framePath()) return null;
    const boxes = allBoxes();
    if (d.tag === "body") return document.body && document.body.isContentEditable ? document.body : null;
    if (d.id) { const el = document.getElementById(d.id); if (el && boxes.includes(el)) return el; }
    if (d.name) { const el = boxes.find((b) => b.getAttribute("name") === d.name); if (el) return el; }
    if (d.label) { const el = boxes.find((b) => labelOf(b).slice(0, 120) === d.label); if (el) return el; }
    const el = boxes[d.index];
    return el && el.tagName.toLowerCase() === d.tag ? el : null;
  }

  // ---- what was taught, per page
  async function maps() {
    const { maps } = await chrome.storage.local.get("maps");
    return maps || {};
  }
  async function teach(part) {
    const el = lastRightClicked;
    if (!el) return;
    const all = await maps();
    const key = pageKey();
    const d = describe(el);
    const same = (x) => x.frame === d.frame && x.tag === d.tag && x.id === d.id && x.name === d.name
      && x.label === d.label && x.index === d.index;
    const list = (all[key] || []).filter((x) => !same(x) && (part === "forget" || x.part !== part || x.frame !== d.frame));
    if (part !== "forget") list.push(Object.assign({ part }, d));
    all[key] = list;
    await chrome.storage.local.set({ maps: all });
    flash(el, part === "forget" ? "Session Scribe: forgotten" : "Session Scribe: " + SS_PART_NAME[part]);
  }

  // ---- filling
  function setValue(el, text) {
    el.focus();
    if (el.isContentEditable) {
      const sel = window.getSelection();
      const range = document.createRange();
      range.selectNodeContents(el);
      sel.removeAllRanges();
      sel.addRange(range);
      // insertText goes through the editor (TinyMCE, CKEditor…) the way typing does
      if (!document.execCommand("insertText", false, text)) el.innerText = text;
    } else {
      if (el.tagName === "INPUT") text = text.replace(/\s*\n\s*/g, "; ");   // one-line box: lines become "a; b"
      const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto, "value").set.call(el, text);
      el.dispatchEvent(new Event("input", { bubbles: true }));
    }
    el.dispatchEvent(new Event("change", { bubbles: true }));
    el.dispatchEvent(new Event("blur", { bubbles: true }));
  }
  async function fill(parts) {
    const list = (await maps())[pageKey()] || [];
    const done = new Set();          // parts filled here
    const used = new Set();          // boxes filled here
    let n = 0;
    const put = (el, part) => {
      setValue(el, parts[part]);
      flash(el, "Filled: " + SS_PART_NAME[part]);
      done.add(part); used.add(el); n++;
    };
    for (const d of list) {          // what you taught comes first
      if (!parts[d.part]) continue;
      const el = find(d);
      if (el && !used.has(el)) put(el, d.part);
    }
    // then TheraNest's own boxes, by their names (Session Focus, Therapeutic Intervention, …)
    const taught = new Set(list.map((d) => d.part));
    for (const [part, re] of SS_AUTO) {
      if (!parts[part] || done.has(part) || taught.has(part)) continue;
      // visible boxes only: rich-text editors keep a hidden plain box behind the one you see
      const el = allBoxes().find((b) => !used.has(b) && visible(b) && re.test(nameOf(b)));
      if (el) put(el, part);
    }
    return n;
  }
  // ---- a short outline on the box, so you see what happened
  function flash(el, text) {
    const old = el.style.outline;
    el.style.outline = "3px solid #24645a";
    const tip = document.createElement("div");
    tip.textContent = text;
    Object.assign(tip.style, { position: "fixed", zIndex: 2147483647, background: "#24645a", color: "#fff",
      font: "12px system-ui, sans-serif", padding: "3px 8px", borderRadius: "4px", pointerEvents: "none" });
    const r = el.getBoundingClientRect();
    tip.style.left = Math.max(4, r.left) + "px";
    tip.style.top = Math.max(4, r.top - 24) + "px";
    // never inside editable text (an editor frame's body is the note itself): outside the body then
    const host = document.body && !document.body.isContentEditable ? document.body : document.documentElement;
    host.appendChild(tip);
    setTimeout(() => { el.style.outline = old; tip.remove(); }, 1800);
  }

  chrome.runtime.onMessage.addListener((msg, sender, reply) => {
    if (msg.type === "teach") { teach(msg.part); return; }
    if (msg.type === "fill") {
      fill(msg.parts || {}).then((n) => chrome.runtime.sendMessage({ type: "filled", boxes: n }));
      return;
    }
  });

  // (for the tests in tests/extension_test.html)
  window.__ssTest = { pageKey, describe, find, fill, nameOf, teach: (el, part) => { lastRightClicked = el; return teach(part); } };
})();
