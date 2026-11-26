async function post(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw Object.assign(new Error("Request failed"), { status: response.status });
  return response.json();
}

export const requestIntent = (text) => post("/intent", { text });
export const requestProposal = (amount, to_id) => post("/propose", { amount, to_id });
export const requestConfirmation = (proposal_id, approval) =>
  post("/confirm", { proposal_id, approval });

export async function requestChordStatus() {
  const response = await fetch("/auth/chord/status");
  if (!response.ok) throw new Error("Could not check chord setup");
  return response.json();
}

export const enrollChord = (chords) => post("/auth/chord/enroll", { chords });

async function get(path) {
  const response = await fetch(path, { cache: "no-store", signal: AbortSignal.timeout(8_000) });
  if (!response.ok) throw Object.assign(new Error("Request failed"), { status: response.status });
  return response.json();
}

export const requestObserverSettings = () => get("/observer/settings");
export const requestObserverAccessLog = () => get("/observer/access-log");
export const requestObserverView = (token) => get("/observer/view?" + new URLSearchParams({ token }));
export const updateObserverSettings = (level, chords) => post("/observer/settings", { level, chords });
export const revokeObserverAccess = (chords) => post("/observer/revoke", { chords });
export const requestLedgerAlerts = () => get("/ledger/alerts");
export const simulateFraud = () => post("/demo/fraud", { amount: 20_000 });
export const resetDemo = () => post("/demo/reset", {});
