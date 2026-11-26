import { requestLedgerAlerts } from "./api.js";
import { poll } from "./poll.js";
import { isSpeaking, speak } from "./speech.js";

export function watchLedger(element, isIdle) {
  const seen = new Set();
  const pending = [];

  async function announce() {
    if (pending.length && isIdle() && !isSpeaking()) {
      await speak(pending.splice(0).join(" "));
    }
  }

  poll(async () => {
    try {
      const { alerts } = await requestLedgerAlerts();
      for (const alert of alerts) {
        const key = JSON.stringify([alert.transaction_id, alert.time, alert.amount, alert.recipient_id]);
        if (seen.has(key)) continue;
        seen.add(key);
        const amount = alert.amount.toLocaleString("en-NG");
        const message = `Warning. A payment of ${amount} naira left your account that you did not approve.`;
        element.textContent = message;
        pending.push(message);
      }
      if (!alerts.length) element.textContent = "";
    } catch {
      // Preserve the last known warning and try again on the next poll.
    }
    void announce();
  }, 5_000);
}
