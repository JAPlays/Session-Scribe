// The boxes a TheraNest page can get, by the names Session Scribe uses for the parts of a document.
// (Shared by the background worker, the popup and the content script.)
const SS_PARTS = [
  ["paragraph", "Session Focus"],
  ["used", "Therapeutic Intervention"],
  ["planned", "Planned Intervention"],
  ["risk", "Risk Assessment"],
  ["note", "Whole note"],
  ["overview", "Session overview"],
  ["plan", "Treatment plan"],
];
const SS_PART_NAME = Object.fromEntries(SS_PARTS);

// TheraNest's progress note boxes, found by their names without teaching (taught boxes come first).
const SS_AUTO = [
  ["paragraph", /^\s*session\s+focus\b/i],
  ["used", /^\s*therapeutic\s+interventions?\b/i],
  ["planned", /^\s*planned\s+interventions?\b/i],
  ["risk", /^\s*risk\s+assessment\b/i],
];
