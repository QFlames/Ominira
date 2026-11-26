4.2 The one flow we build first: "Send money safely"
"A mapping for everything" is too big. We build one trust pipeline:
1. Intent. The user speaks: "send five thousand to Tunde". An LLMturnsitintostructuredJSON
(amount, recipient, purpose).
2. Verification. Plain code (not the LLM) checks the amount, confirms the recipient'sreal
account name through a name lookup, and flags unusual things (large amount, new recipient).
The LLM never decides anything about money.
catches speech-recognition mistakes on numbers and names, which we expect to be the
biggest risk with Nigerian accents.
4. Private authentication. No spoken PIN and no PIN on screen:
PassChord unlocks the layer. PassChords is a published method where you tap with
different finger combinations on the touchscreen. It has no audio or screen output, so
nobody nearby learns the code. Strength is comparable to a 4- digit PIN (about 12.6 vs 12.7
bits). In a study of 16 blind participants it took about 2.67 seconds versus 7.52 seconds for
a screen-reader PIN. Caveats: the study was in the US, small, average age 51, and the
failure rate was still 16.3%, so we need a fallback [https;//yyyy.yy,sigagcessorg/.?p—_n.
A WebAuthn fingerprint signs the specific transaction. The challenge includes a hash of
the amount and recipient, so the signature approves only what was read back. With
WebAuthn the phone's secure hardware matches the fingerprint; the server only receives
a public key and a signed response, and the private key never leaves the device
(https://duo.com/learn/what-is-webauthn ; https://autho.com/blog/webauthn-a-short-
in
Can a fingerprint be read from the screen? NO. A normal touchscreen cannot capture
ridge detail, and apps cannot get raw prints from under- display sensors either (that
second point is our understanding, not sourced). We use the phone's built-in fingerprint
sensor through WebAuthn.
Why not voice-only authentication? Voices can be spoofed. This is our judgment, not
researched.
Why not just earphones for private audio? Researchers note headphones reduce
awareness of surroundings [https://arxiv.org/pdf/1506.00930.pdfl.
5. Executeandconfirm. The mock bank processes the transfer; theappspeaksareceiptand
writes an audit log.
