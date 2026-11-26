import { enrollChord, requestChordStatus } from "./api.js";
import { captureChordSequence } from "./chord.js";
import { speak } from "./speech.js";

const status = document.getElementById("status");
const capture = document.getElementById("capture");
let first;

function show(text) {
  status.textContent = text;
}

async function checkStatus() {
  try {
    const { enrolled } = await requestChordStatus();
    if (enrolled) {
      show("Your chord is already set up. Go back to transfers to use it.");
    } else {
      show("Start setup when you are ready to tap your chord.");
      capture.disabled = false;
    }
  } catch {
    show("I could not check setup. Refresh the page to try again.");
  }
}

capture.addEventListener("click", async () => {
  capture.disabled = true;
  let saved = false;
  try {
    const current = await captureChordSequence();
    if (!first) {
      first = current;
      capture.textContent = "Tap your chord again";
      show("Tap the same chord sequence again to confirm it.");
      return;
    }

    const matches = first.every((value, index) => value === current[index]);
    first = undefined;
    capture.textContent = "Start setup";
    if (!matches) {
      show("The two entries did not match. Start setup again.");
      return;
    }
    await enrollChord(current);
    saved = true;
    show("Chord saved.");
    await speak("Chord saved.");
  } catch (error) {
    if (error.name === "AbortError") {
      show("Chord capture cancelled. You can try again.");
    } else {
      show("I could not save your chord. Check your setup and try again.");
    }
  } finally {
    capture.disabled = saved;
    if (!saved) capture.focus();
  }
});

if (new URLSearchParams(location.search).get("demo") === "1") {
  document.getElementById("back-to-transfers").href = "./?demo=1";
}

void checkStatus();
