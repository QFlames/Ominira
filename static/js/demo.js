import { simulateFraud, resetDemo } from "./api.js";

const enabled = new URLSearchParams(location.search).get("demo") === "1";
const status = document.getElementById("status");
const controls = document.getElementById("demo-controls");
const fraud = document.getElementById("simulate-fraud");
const reset = document.getElementById("reset-demo");

async function run(action, success) {
  fraud.disabled = reset.disabled = true;
  status.textContent = "Working.";
  try {
    await action();
    status.textContent = success;
  } catch (error) {
    status.textContent = error.status === 404
      ? "Demo mode is off. Start the server with DEMO_MODE=1 uvicorn main:app."
      : error.status === 400
        ? "The demo payment could not be sent. Reset the demo to restore the starting balance."
        : "I could not complete this demo action. Check that the server is running and try again.";
  } finally {
    fraud.disabled = reset.disabled = false;
  }
}

if (enabled) {
  controls.hidden = false;
  document.getElementById("demo-back").href = "./?demo=1";
  status.textContent = "Simulate a 20,000 naira payment outside the app, or reset the demo.";
  fraud.addEventListener("click", () => void run(simulateFraud, "Demo payment sent. Check for an alert."));
  reset.addEventListener("click", () => void run(resetDemo, "Demo balances and ledger reset."));
}
