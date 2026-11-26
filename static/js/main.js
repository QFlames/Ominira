import { APP_NAME } from "../config.js";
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

document.title = APP_NAME;
byId("app-name").textContent = APP_NAME;
byId("speech-help").hidden = canListen;

function showState(state) {
  const idle = state === "idle";
  const review = state === "review";
  speak.disabled = !idle || !canListen;
  input.disabled = send.disabled = !idle;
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
});

showState("idle");
if (!canListen) status.textContent = "Type a transfer request to get started.";
speak.addEventListener("click", flow.startVoice);
repeat.addEventListener("click", flow.repeat);
cancel.addEventListener("click", flow.cancel);
yes.addEventListener("click", flow.approve);
no.addEventListener("click", flow.cancel);
byId("request").addEventListener("submit", (event) => {
  event.preventDefault();
  flow.startTyped(input.value);
});
