export function getApproval(proposal) {
  return { type: "simulated", proposal_hash: proposal.proposal_hash };
}
