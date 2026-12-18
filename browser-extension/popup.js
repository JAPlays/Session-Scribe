const $ = (id) => document.getElementById(id);
const send = (msg) => new Promise((ok) => chrome.runtime.sendMessage(msg, ok));
const THERANEST = /^https:\/\/[^/]+\.theranest\.com\//i;

// the same page key as content.js (numbers in the address don't matter)
function norm(s) {
  return (s || "").toLowerCase()
    .replace(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/g, "*")
    .replace(/\d+/g, "*");
}
function pageKey(url) {
  const u = new URL(url);
  return norm(u.pathname) + (u.hash ? norm(u.hash.split("?")[0]) : "");
}

function message(text, bad) {
  $("msg").textContent = text || "";
  $("msg").className = bad ? "bad" : "muted";
}

let tab = null;

async function taught() {
  if (!tab || !THERANEST.test(tab.url || "")) {
    $("taught").textContent = "Open a TheraNest page to fill or teach its boxes.";
    $("forget").hidden = true;
    return [];
  }
  const { maps } = await chrome.storage.local.get("maps");
  const parts = ((maps || {})[pageKey(tab.url)] || []).map((d) => d.part);
  $("taught").textContent = (parts.length
    ? `Taught on this kind of page: ${parts.map((p) => SS_PART_NAME[p]).join(", ")}. `
    : "") + "Session Focus, Therapeutic Intervention, Planned Intervention and Risk Assessment are found by "
    + "their names; if one is missed, right-click it ▸ Session Scribe: this box gets….";
  $("forget").hidden = !parts.length;
  return parts;
}

async function refresh() {
  [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const { port } = await chrome.storage.local.get("port");
  $("pair").hidden = !!port;
  $("main").hidden = !port;
  if (!port) return;
  const parts = await taught();
  const r = await send({ type: "status" });
  const d = r && r.data || {};
  $("ready").hidden = $("fill").hidden = true;
  if (!r || r.status !== 200) {
    $("state").textContent = d.error || "Session Scribe isn't answering.";
    $("state").className = "bad";
    return;
  }
  $("state").className = "muted";
  if (d.locked) { $("state").textContent = "Session Scribe is locked. Unlock it first."; return; }
  if (!d.ready) {
    $("state").textContent = "Nothing sent yet. In Session Scribe, open the note and click “Send to browser”.";
    return;
  }
  const x = d.ready;
  $("state").textContent = "Ready to fill:";
  $("what").textContent = `${x.code} · ${x.what}`;
  const m = Math.floor(x.expires_in / 60), s = String(x.expires_in % 60).padStart(2, "0");
  $("when").textContent = (x.date ? x.date + " · " : "") + `offered for ${m}:${s} more`;
  $("ready").hidden = false;
  // the button names the patient, so you check you're on the right record before filling
  $("fill").textContent = `Fill ${x.code}'s ${x.what.toLowerCase()} here`;
  $("fill").hidden = false;
  $("fill").disabled = !tab || !THERANEST.test(tab.url || "");
}

$("pairBtn").onclick = async () => {
  message("Pairing…");
  const r = await send({ type: "pair", code: $("code").value });
  if (r && r.ok) { message("Paired."); $("code").value = ""; refresh(); }
  else message((r && r.error) || "Not paired.", true);
};
$("fill").onclick = async () => {
  $("fill").disabled = true;
  message("Filling…");
  const r = await send({ type: "fill", tabId: tab.id });
  if (r && r.ok) {
    message(`Filled ${r.boxes} box${r.boxes === 1 ? "" : "es"}. Check them in TheraNest before you save.`);
    refresh();
  } else {
    message((r && r.error) || "Nothing was filled.", true);
    $("fill").disabled = false;
  }
};
$("forget").onclick = async () => {
  if (!tab || !confirm("Forget which boxes on this kind of TheraNest page get which part?")) return;
  const { maps } = await chrome.storage.local.get("maps");
  const all = maps || {};
  delete all[pageKey(tab.url)];
  await chrome.storage.local.set({ maps: all });
  refresh();
};
$("unpair").onclick = async () => {
  if (!confirm("Unpair from Session Scribe? You'll need a new pairing code to fill again.")) return;
  await send({ type: "unpair" });
  refresh();
};
refresh();
setInterval(refresh, 5000);
