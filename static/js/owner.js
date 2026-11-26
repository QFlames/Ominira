import { requestObserverSettings, requestObserverAccessLog,
  updateObserverSettings, revokeObserverAccess } from "./api.js";
import { captureChordSequence } from "./chord.js";
import { poll } from "./poll.js";
import { speak } from "./speech.js";

const labels = {
  none: "Off",
  alerts_only: "Alerts only",
  realtime: "All payments, with details masked",
};
const status = document.getElementById("status");
const current = document.getElementById("current-level");
const lastLook = document.getElementById("last-look");
const select = document.getElementById("sharing-level");
const save = document.getElementById("save-settings");
const revoke = document.getElementById("revoke");
const copy = document.getElementById("copy-link");
const fallback = document.getElementById("share-fallback");
const shareUrl = document.getElementById("share-url");
let settings;
let busy = false;

function say(text) {
  status.textContent = text;
  return speak(text);
}

function controls() {
  select.disabled = save.disabled = busy || !settings;
  copy.disabled = busy || !settings || settings.revoked || settings.level === "none";
  copy.textContent = shareUrl.value ? "Copy observer link" : "Get observer link";
  revoke.disabled = busy || !settings || settings.revoked;
}

function showSettings(next) {
  settings = next;
  select.value = next.level;
  current.textContent = "Current level: " + labels[next.level] + (next.revoked ? " (revoked)" : "");
  if (next.revoked || next.level === "none") {
    fallback.hidden = true;
    shareUrl.value = "";
  }
}

async function setup() {
  try {
    showSettings(await requestObserverSettings());
    status.textContent = settings.level === "none"
      ? "Choose Alerts only or All payments, then save to get an observer link."
      : "Get your observer link, or choose a different sharing level.";
  } catch {
    status.textContent = "I could not load sharing settings. Refresh to try again.";
  }
  controls();
}

poll(async () => {
  try {
    const { entries } = await requestObserverAccessLog();
    lastLook.textContent = "Observer last looked: " +
      (entries.length ? entries[0].timestamp + " UTC" : "Never.");
  } catch {
    lastLook.textContent = "Observer last looked: unavailable.";
  }
}, 5_000);

async function run(action) {
  if (busy) return;
  busy = true;
  controls();
  try {
    await action();
  } catch (error) {
    const messages = {
      403: "That chord was not right. Try again.",
      429: "Too many tries. Please wait a minute.",
    };
    await say(error.name === "AbortError" ? "Cancelled." :
      messages[error.status] || "I could not complete that request. Please try again.");
  } finally {
    busy = false;
    controls();
  }
}

async function verifyOwner() {
  await say("Tap your chord to continue.");
  return captureChordSequence();
}

document.getElementById("privacy-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const level = select.value;
  void run(async () => {
    const result = await updateObserverSettings(level, await verifyOwner());
    showSettings(result);
    if (level !== "none") showLink(result.token);
    await say("Sharing updated. " + labels[level] + ".");
  });
});

revoke.addEventListener("click", () => void run(async () => {
  showSettings(await revokeObserverAccess(await verifyOwner()));
  await say("Observer access revoked.");
}));

function showLink(token) {
  const url = new URL("./observer.html", location.href);
  url.searchParams.set("token", token);
  shareUrl.value = url.href;
  fallback.hidden = false;
}

copy.addEventListener("click", () => void run(async () => {
  if (shareUrl.value) {
    // Clipboard access starts during the click, before any other wait.
    try {
      await navigator.clipboard.writeText(shareUrl.value);
      await say("Observer link copied.");
    } catch {
      shareUrl.focus();
      shareUrl.select();
      await say("Automatic copy is unavailable. Copy the selected link from the text box.");
    }
    return;
  }

  const chord = await verifyOwner();
  const latest = await requestObserverSettings();
  if (latest.revoked || latest.level === "none") {
    showSettings(latest);
    return say("Turn on sharing before copying an observer link.");
  }
  const result = await updateObserverSettings(latest.level, chord);
  showSettings(result);
  showLink(result.token);
  await say("Observer link ready. Press Copy observer link.");
}));

if (new URLSearchParams(location.search).get("demo") === "1") {
  document.getElementById("back-to-transfers").href = "./?demo=1";
}

void setup();
