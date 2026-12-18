// Session Scribe — fill TheraNest: the only part that talks to Session Scribe (http://127.0.0.1 on this
// computer). Patient text passes through here on its way into the page and is never stored.
importScripts("parts.js");

const THERANEST = /^https:\/\/[^/]+\.theranest\.com\//i;

async function pairing() {
  const { port, secret } = await chrome.storage.local.get(["port", "secret"]);
  return port && secret ? { port, secret } : null;
}

async function call(path, method = "GET", body = null) {
  const p = await pairing();
  if (!p) return { status: 0, data: { error: "Not paired yet — enter the pairing code from Session Scribe's Settings." } };
  try {
    const r = await fetch(`http://127.0.0.1:${p.port}${path}`, {
      method,
      headers: Object.assign({ "X-Session-Scribe-Token": p.secret },
                             body ? { "Content-Type": "application/json" } : {}),
      body: body ? JSON.stringify(body) : undefined,
      cache: "no-store",
      credentials: "omit",
    });
    let data = {};
    try { data = await r.json(); } catch (e) { /* empty */ }
    return { status: r.status, data };
  } catch (e) {
    return { status: 0, data: { error: "Session Scribe isn't answering — is it open, with Fill TheraNest turned on in Settings?" } };
  }
}

// ---- right-click menu: teach a box which part it gets
function makeMenus() {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({ id: "ss", title: "Session Scribe: this box gets…", contexts: ["editable"], visible: false });
    for (const [key, name] of SS_PARTS) {
      chrome.contextMenus.create({ id: "ss:" + key, parentId: "ss", title: name, contexts: ["editable"] });
    }
    chrome.contextMenus.create({ id: "ss-sep", parentId: "ss", type: "separator", contexts: ["editable"] });
    chrome.contextMenus.create({ id: "ss:forget", parentId: "ss", title: "Nothing (forget this box)", contexts: ["editable"] });
  });
}
chrome.runtime.onInstalled.addListener(makeMenus);
chrome.runtime.onStartup.addListener(makeMenus);

// only shown on TheraNest pages
function showMenuFor(url) {
  chrome.contextMenus.update("ss", { visible: THERANEST.test(url || "") }, () => void chrome.runtime.lastError);
}
chrome.tabs.onActivated.addListener(({ tabId }) =>
  chrome.tabs.get(tabId, (t) => !chrome.runtime.lastError && showMenuFor(t.url)));
chrome.tabs.onUpdated.addListener((tabId, info, tab) => { if (tab.active && (info.url || info.status)) showMenuFor(tab.url); });

chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (!tab || !THERANEST.test(tab.url || "") || !String(info.menuItemId).startsWith("ss:")) return;
  const part = String(info.menuItemId).slice(3);
  chrome.tabs.sendMessage(tab.id, { type: "teach", part }, { frameId: info.frameId || 0 },
                          () => void chrome.runtime.lastError);
});

// ---- the popup's requests
let filling = null;   // { tabId, boxes, timer } while the page's frames report back

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg.type === "status") {
    call("/v1/status").then(reply);
    return true;
  }
  if (msg.type === "pair") {
    const m = /^SS1-(\d{2,5})-([A-Za-z0-9_-]{16,})$/.exec((msg.code || "").trim());
    if (!m) { reply({ ok: false, error: "That isn't a Session Scribe pairing code (it starts with SS1-)." }); return; }
    chrome.storage.local.set({ port: Number(m[1]), secret: m[2] })
      .then(() => call("/v1/status"))
      .then((r) => reply(r.status === 200 ? { ok: true } : { ok: false, error: r.data.error || `Not accepted (${r.status}).` }));
    return true;
  }
  if (msg.type === "unpair") {
    chrome.storage.local.remove(["port", "secret"]).then(() => reply({ ok: true }));
    return true;
  }
  if (msg.type === "fill") {
    (async () => {
      const tab = await chrome.tabs.get(msg.tabId);
      if (!THERANEST.test(tab.url || "")) return reply({ ok: false, error: "Open the TheraNest page to fill first." });
      const r = await call("/v1/fill");
      if (r.status !== 200) return reply({ ok: false, error: r.data.error || `Session Scribe said no (${r.status}).` });
      // Every frame of the page fills the boxes it was taught and reports how many; the text isn't kept.
      filling = { tabId: msg.tabId, boxes: 0 };
      chrome.tabs.sendMessage(msg.tabId, { type: "fill", parts: r.data.parts }, () => void chrome.runtime.lastError);
      setTimeout(async () => {
        const n = filling ? filling.boxes : 0;
        filling = null;
        if (n) await call("/v1/done", "POST", { boxes: n });
        reply({ ok: n > 0, boxes: n, code: r.data.code, what: r.data.what,
                error: n ? "" : "No boxes for this document on this page. Open the progress note's edit page, or "
                                + "right-click each box once ▸ Session Scribe: this box gets…" });
      }, 900);
    })();
    return true;
  }
  if (msg.type === "filled" && filling && sender.tab && sender.tab.id === filling.tabId) {
    filling.boxes += msg.boxes || 0;
  }
});
