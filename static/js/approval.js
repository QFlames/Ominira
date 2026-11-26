import { captureChordSequence } from "./chord.js";

export async function getApproval(proposal, say, prompt = "Tap your chord to approve.") {
  await say(prompt);
  const chords = await captureChordSequence();
  return { type: "passchord", chords, proposal_hash: proposal.proposal_hash };
}
