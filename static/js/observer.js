import { requestObserverView } from "./api.js";
import { poll } from "./poll.js";

const token = new URLSearchParams(location.search).get("token");
const status = document.getElementById("observer-status");
const alert = document.getElementById("observer-alert");
const integrity = document.getElementById("integrity");
const items = document.getElementById("observer-items");
let displayedItems;

function setText(element, text) {
  if (element.textContent !== text) element.textContent = text;
}

function showItems(payments) {
  const key = JSON.stringify(payments);
  if (displayedItems === key) return;
  displayedItems = key;
  items.replaceChildren(...payments.map((payment) => {
    const item = document.createElement("li");
    const result = payment.status === "mismatch" ? "Mismatch" : "Matched";
    item.textContent = `${result} ? ${payment.recipient_initials} ? ${payment.amount_band} naira ? ${payment.time} UTC`;
    return item;
  }));
  items.hidden = payments.length === 0;
}

function show(statusText, alertText = "", verified, payments = []) {
  setText(status, statusText);
  setText(alert, alertText);
  if (typeof verified === "boolean") {
    setText(integrity, "Log integrity: " + (verified ? "verified" : "NOT verified"));
    integrity.hidden = false;
  } else {
    integrity.hidden = true;
  }
  showItems(payments);
}

async function refresh() {
  try {
    const result = await requestObserverView(token);
    if (result.visible === false) {
      show(result.message, "", result.log_integrity);
    } else if (result.status === "attention") {
      show("", "ATTENTION: a payment the account owner did not approve.",
        result.log_integrity, result.items);
    } else {
      show("All clear", "", result.log_integrity, result.items);
    }
  } catch (error) {
    show(error.status === 403
      ? "This observer link is invalid or has been revoked."
      : "I could not refresh the observer view. Trying again.");
  }
}

if (token) poll(refresh, 3_000);
else show("Open an observer link shared by the account owner.");
