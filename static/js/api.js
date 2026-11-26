async function post(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error("Request failed");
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
