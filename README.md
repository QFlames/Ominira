# Ominira

*Your money. Your decision.*

Ominira is a voice-first banking prototype designed to help blind and low-vision people send money independently. It reads the amount, recipient, and bank back before the sender approves with a private finger-tap sequence. After the transfer, it compares what the app approved with what the bank recorded and warns about unexplained debits.

**MOCK BANK · All accounts, balances, and transfers are simulated in SQLite. The app never connects to a real bank or moves real money.**

## Run locally

Use Ubuntu 22.04 or WSL with Python 3.10. From the project folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
DEMO_MODE=1 uvicorn main:app
```

Open [the demo in Chrome](http://localhost:8000/?demo=1). You can type transfer requests if the microphone is unavailable. The observer URL contains a private token, so add `--no-access-log` to the server command if you want to keep it out of Uvicorn's access logs.

Run the tests from the same activated environment:

```bash
pytest
```

The suite uses temporary databases. The current suite reports **69 passed**.

## Six-step demo

1. **Set up the owner and observer.** Open the demo as Demo User. If prompted, set up your chord by entering the same six taps twice. Use one to four fingers per tap, or keys **1–4** for desktop testing. Under **Who can see what**, choose **All payments, with details masked**, save with your chord, and copy the observer link. Keep the observer and transfer pages open separately.
2. **Make a normal transfer.** Say or type “send five thousand to Tunde.” Check the read-back, say or press **Yes**, then enter your chord. On a fresh demo balance, the receipt shows **₦95,000** remaining.
3. **Show the matched transaction.** The observer sees **All clear** and a **Matched** row with initials **A.T.** and an amount band. The observer only sees masked payment details.
4. **Simulate an out-of-app debit.** From the transfer page, open **Demo controls** and press **Simulate fraud**. This posts a mock ₦20,000 payment to Musa Ibrahim directly to the mock bank.
5. **Show the observer alert.** The observer page polls every three seconds. It shows **ATTENTION: a payment the account owner did not approve** and a masked **Mismatch** entry.
6. **Show the owner's warning.** The transfer page polls every five seconds. It displays the warning and announces it once while the transfer flow is idle: “Warning. A payment of 20,000 naira left your account that you did not approve.”

For another run, **Reset demo** restores starting balances and clears transfers and audit history. It keeps your enrolled chord and observer settings.

## Security model

- **Read-back before approval.** Fixed code parses the request, checks the amount and recipient, and reads back the recipient name, bank, amount, and any warnings. The server checks the transfer again before it commits.
- **Approval tied to the proposal.** A SHA-256 hash covers the sender, recipient, amount, recipient name, and bank. Confirmation requires the same hash and a live, unused proposal. Proposals expire after two minutes.
- **Private chord.** The server stores an `scrypt` hash with a random 16-byte salt and compares hashes during verification. Three failed attempts trigger a 60-second lockout. The tap sequence does not go into the audit log.
- **Read-only observer.** Sharing starts off. The owner uses a chord to change the sharing level or revoke access. A valid link shows only the permitted amount bands, recipient initials, status, and timestamps. Observer visits are logged, and the page reports whether the audit hash chain verifies.

## Known limits

- This is a single-owner demo. It has no production identity or session system, and WebAuthn is still planned. Simulated approvals are enabled by default. Set `DEMO_ALLOW_SIMULATED=0` to require a chord for transfers while keeping the fraud demo available through `DEMO_MODE=1`.
- The short chord has only 4,096 possible sequences. The salt and slow hash raise the cost of guessing, and the lockout limits online attempts. A copied observer link grants its current read permissions until the owner turns sharing off or revokes it.
- Proposals live in one server process and disappear on restart. Bank writes and audit writes use separate databases. The audit hash chain can detect changes within the stored chain, but it cannot prove the log is complete if its tail is deleted.
- Reconciliation uses amount, recipient, and transaction order because the mock bank's transfer call does not return transaction IDs. Identical payments in the same second can be ambiguous, and a mismatch indicates a debit without a matching app approval.
- Speech depends on the browser and the microphone. The typed request and on-screen approval controls provide a fallback.
