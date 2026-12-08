// Approximate preview mapping: NUX MG-101 amp/cab -> NAM capture + cab IR.
// These are the closest of the 7 demo captures; they are NOT the MG-101 models.
// .ir/.di extensions keep IDM from intercepting .wav fetches (empty 204).
export const PREVIEW_MODELS = [
  { key: "jc", name: "Roland JC-120", url: "/preview/models/jc.nam" },
  { key: "deluxe", name: "Fender Deluxe Reverb", url: "/preview/models/deluxe-a2.nam" },
  { key: "ac10", name: "Vox AC10", url: "/preview/models/ac10.nam" },
  { key: "jcm", name: "Marshall JCM800", url: "/preview/models/jcm.nam" },
  { key: "dumble", name: "Dumble ODS", url: "/preview/models/dumble.nam" },
  { key: "ampeg", name: "Ampeg V-2", url: "/preview/models/ampeg.nam" },
  { key: "5153", name: "EVH 5153", url: "/preview/models/5153.nam" },
];

export const PREVIEW_IRS = [
  { key: "mesa", name: "Mesa 412 OS", url: "/preview/irs/mesa.ir" },
  { key: "celestion", name: "Celestion G12 Vintage", url: "/preview/irs/celestion.ir" },
  { key: "eminence", name: "Eminence Governor", url: "/preview/irs/eminence.ir" },
  { key: "ampeg", name: "Ampeg 8x10", url: "/preview/irs/ampeg.ir" },
];

export { PREVIEW_INPUTS } from "./selectDi.js";

const AMP_KEYS = {
  "JAZZ CLEAN": "jc",
  "DELUXE RVB": "deluxe",
  "BASS MATE": "ampeg",
  TWEEDY: "deluxe",
  "TWIN RVB": "deluxe",
  HIWIRE: "jcm",
  "CALI CRUNCH": "jcm",
  "CLASS A15": "ac10",
  "CLASS A30": "ac10",
  "PLEXI 100": "jcm",
  "PLEXI 45": "jcm",
  "BRIT 800": "jcm",
  "1987X 50W": "jcm",
  "SLO 100": "5153",
  "FIREMAN HBE": "5153",
  "DUAL RECT": "5153",
  "DIE VH4": "5153",
  "VIBRO KING": "deluxe",
  BUDDA: "dumble",
  "MR.Z 38": "dumble",
  "SUPER RVB": "deluxe",
  "BRIT BLUES": "jcm",
  "MATCH D30": "ac10",
  "BRIT 2000": "5153",
  "UBER HIGAIN": "5153",
};

const CAB_KEYS = {
  "JAZZ 212": "celestion",
  "BLACK 112": "eminence",
  "TWEED 410": "eminence",
  "TWEED 112": "eminence",
  "TWIN 212": "eminence",
  "CUSTOM 412": "celestion",
  "CALI 112": "mesa",
  "BLUE 112": "celestion",
  "BLUE 212": "celestion",
  "GREEN 412": "celestion",
  "G12L 412": "celestion",
  "T75 412": "celestion",
  "V30 412": "mesa",
  "SLO 412": "mesa",
  "HBE 412": "mesa",
  "RECT 412": "mesa",
  "BOTM 412": "mesa",
  "VIBRO 212": "eminence",
  "EVL 112": "eminence",
  "BUTQ 212": "eminence",
  "SUPER 212": "eminence",
  "BRIT 212": "celestion",
  "DC 212": "celestion",
  "G12M 412": "celestion",
  "UBER 412": "mesa",
  "YK 412": "mesa",
  COLLECTION: "mesa",
};

export function buildPreviewAssets(sel, { userModel = null, userIr = null, ab = false } = {}) {
  const useUserModel = Boolean(ab && userModel);
  const useUserIr = Boolean(ab && userIr);
  const models = sel.models.map((m) => ({ ...m, default: !useUserModel && m.default }));
  if (userModel) models.push({ name: userModel.name, url: userModel.url, default: useUserModel });
  const irs = sel.irs.map((i) => ({ ...i, default: !useUserIr && i.default }));
  if (userIr) irs.push({ name: userIr.name, url: userIr.url, default: useUserIr });
  return { models, irs };
}

export function previewSelection(tone) {
  const ampName = String(tone?.blocks?.amp?.model || "").trim().toUpperCase();
  const cabName = String(tone?.blocks?.cab?.model || "").trim().toUpperCase();
  const ampKey = AMP_KEYS[ampName] || "jcm";
  const irKey = ampName === "BASS MATE" ? "ampeg" : CAB_KEYS[cabName] || "mesa";
  const amp = PREVIEW_MODELS.find((m) => m.key === ampKey) || PREVIEW_MODELS[3];
  const ir = PREVIEW_IRS.find((i) => i.key === irKey) || PREVIEW_IRS[0];
  return {
    ampKey,
    irKey,
    amp,
    ir,
    models: PREVIEW_MODELS.map((m) => ({ name: m.name, url: m.url, default: m.key === ampKey })),
    irs: PREVIEW_IRS.map((i) => ({ name: i.name, url: i.url, default: i.key === irKey })),
  };
}
