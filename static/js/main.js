import { APP_NAME } from "../config.js";
import { watchLedger } from "./alerts.js";
import { requestChordStatus } from "./api.js";
import { createFlow } from "./flow.js";
import { canListen } from "./speech.js";

const byId = (id) => document.getElementById(id);
const status = byId("status");
const heard = byId("heard");
const speak = byId("speak");
const input = byId("transfer-text");
const send = byId("send");
const repeat = byId("repeat");
const cancel = byId("cancel");
const yes = byId("yes");
const no = byId("no");
const setup = byId("setup-chord");
const demoButton = byId("demo-approval");
const demo = new URLSearchParams(location.search).get("demo") === "1";
let enrolled = false;
let setupChecked = false;
let idle = true;
byId("demo-link").hidden = !demo;
if (demo) {
  byId("owner-link").href = "./owner.html?demo=1";
  setup.href = "./setup.html?demo=1";
}

document.title = APP_NAME;
byId("app-name").textContent = APP_NAME;
byId("speech-help").hidden = canListen;

function showState(state) {
  idle = state === "idle";
  const review = state === "review";
  const ready = setupChecked && (enrolled || demo);
  speak.disabled = !idle || !ready || !canListen;
  input.disabled = send.disabled = !idle || !ready;
  demoButton.hidden = !demo || !review;
  repeat.disabled = yes.disabled = no.disabled = !review;
  cancel.disabled = idle || state === "confirming";
}

const flow = createFlow({
  showStatus: (text) => { status.textContent = text; },
  showHeard: (text) => {
    heard.textContent = "I heard: " + text;
    heard.hidden = false;
  },
  showState,
  canApprove: () => enrolled,
});

showState("idle");
async function checkSetup() {
  try {
    ({ enrolled } = await requestChordStatus());
    setup.hidden = enrolled;
    if (!enrolled) {
      status.textContent = "Set up your chord before approving a transfer.";
    } else if (!canListen) {
      status.textContent = "Type a transfer request to get started.";
    }
  } catch {
    setup.hidden = false;
    status.textContent = "I could not check your chord setup. Refresh the page to try again.";
  }
  setupChecked = true;
  showState("idle");
}
void checkSetup();
speak.addEventListener("click", flow.startVoice);
repeat.addEventListener("click", flow.repeat);
cancel.addEventListener("click", flow.cancel);
yes.addEventListener("click", () => flow.approve());
demoButton.addEventListener("click", () => flow.approve(true));
no.addEventListener("click", flow.cancel);
byId("request").addEventListener("submit", (event) => {
  event.preventDefault();
  flow.startTyped(input.value);
});

watchLedger(byId("ledger-warning"), () => idle);
