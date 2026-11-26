import { requestIntent, requestProposal, requestConfirmation } from "./api.js";
import { getApproval } from "./approval.js";
import { canListen, cancelListening, cancelSpeech, listen, speak } from "./speech.js";

const YES = new Set(["yes", "yeah", "confirm", "okay", "go ahead"]);
const NO = new Set(["no", "cancel", "stop"]);
const EXPIRED = "That took too long, so I cancelled it for your safety. Please say it again.";

export function createFlow({ showStatus, showHeard, showState, canApprove }) {
  let state = "idle";
  let sequence = 0;
  let proposal;

  function setState(next) {
    state = next;
    showState(state);
  }

  function say(text) {
    showStatus(text);
    return speak(text);
  }

  function finish(text) {
    sequence++;
    proposal = undefined;
    cancelListening();
    setState("idle");
    void say(text);
  }

  async function review() {
    const run = ++sequence;
    cancelListening();
    setState("readback");
    const prompt = canListen
      ? "Say yes to approve, or no to cancel"
      : "Press Yes to approve, or No to cancel.";
    await say(proposal.readback_speech + " " + prompt);
    if (run !== sequence) return;
    setState("review");
    if (!canListen) return;
    try {
      const raw = await listen();
      if (run !== sequence) return;
      showHeard(raw);
      const answer = raw.toLowerCase().trim().replace(/[.!?]+$/, "").trim();
      if (YES.has(answer)) await approve();
      else if (NO.has(answer)) cancel();
      else await say("Please use Yes or No, or press Repeat to listen again.");
    } catch (error) {
      if (run === sequence) await say(error.message + ". Use Yes or No, or press Repeat.");
    }
  }

  async function submit(text, run) {
    setState("checking");
    showStatus("Checking your request.");
    try {
      const intent = await requestIntent(text);
      if (run !== sequence) return;
      if (!intent.ok) return finish(intent.message);
      const result = await requestProposal(intent.amount, intent.recipient_id);
      if (run !== sequence) return;
      if (!result.ok) return finish(result.readback_speech);
      proposal = result;
      await review();
    } catch {
      if (run === sequence) finish("I could not prepare the transfer. Please try again.");
    }
  }

  async function startVoice() {
    if (state !== "idle" || !canListen) return;
    const run = ++sequence;
    cancelSpeech();
    setState("listening");
    showStatus("Listening. Say who you want to pay and how much.");
    try {
      const raw = await listen();
      if (run !== sequence) return;
      showHeard(raw);
      await submit(raw, run);
    } catch (error) {
      if (run === sequence) finish(error.message);
    }
  }

  function startTyped(text) {
    if (state !== "idle" || !text.trim()) return;
    cancelSpeech();
    void submit(text.trim(), ++sequence);
  }

  async function approve(simulated = false) {
    if (state !== "review") return;
    sequence++;
    cancelListening();
    if (!simulated && !canApprove()) {
      return say("Set up your chord first, or use the demo approval button.");
    }
    try {
      let prompt;
      while (true) {
        setState("confirming");
        const approval = simulated
          ? { type: "simulated", proposal_hash: proposal.proposal_hash }
          : await getApproval(proposal, say, prompt);
        showStatus("Confirming your transfer.");
        const receipt = await requestConfirmation(proposal.proposal_id, approval);
        if (!simulated && receipt.message === "That chord was not right.") {
          prompt = "That chord was not right. Try again.";
          continue;
        }
        if (!receipt.ok && /expired/i.test(receipt.message || "")) return finish(EXPIRED);
        return finish(receipt.readback_speech || receipt.message || "The transfer was declined.");
      }
    } catch (error) {
      if (error.name === "AbortError") return finish("Transfer cancelled.");
      finish("I could not check the result. Check your balance before trying again.");
    }
  }

  function cancel() {
    if (state !== "idle" && state !== "confirming") finish("Transfer cancelled.");
  }

  function repeat() {
    if (state === "review") void review();
  }

  return { startVoice, startTyped, approve, cancel, repeat };
}
