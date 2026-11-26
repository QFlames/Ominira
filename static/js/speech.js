const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
export const canListen = Boolean(Recognition);

const NO_SPEECH = "I did not hear anything";
export const NO_RECOGNITION = "Voice recognition is unavailable. Type your transfer request.";
let stopListening;
let finishSpeaking;

export const isSpeaking = () => Boolean(finishSpeaking);

export function cancelSpeech() {
  finishSpeaking?.();
  window.speechSynthesis?.cancel();
}

export function speak(text) {
  cancelSpeech();
  if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) return Promise.resolve();
  return new Promise((resolve) => {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "en-NG";
    const timer = setTimeout(() => cancelSpeech(), 30_000);
    finishSpeaking = () => {
      clearTimeout(timer);
      finishSpeaking = undefined;
      resolve();
    };
    utterance.onend = utterance.onerror = () => {
      if (finishSpeaking === finish) finish();
    };
    const finish = finishSpeaking;
    try {
      window.speechSynthesis.speak(utterance);
    } catch {
      finish();
    }
  });
}

export function cancelListening() {
  stopListening?.();
}

export function listen() {
  cancelListening();
  if (!canListen) return Promise.reject(new Error(NO_RECOGNITION));

  return new Promise((resolve, reject) => {
    let recognition;
    let settled = false;
    const timer = setTimeout(() => finish(new Error(NO_SPEECH)), 8_000);

    function finish(error, text) {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      stopListening = undefined;
      try { recognition?.abort(); } catch { /* The recognizer may already be closed. */ }
      if (error) reject(error);
      else resolve(text);
    }

    stopListening = () => finish(new Error("Listening cancelled."));
    function start(language) {
      try {
        const attempt = new Recognition();
        recognition = attempt;
        attempt.lang = language;
        attempt.onresult = (event) => {
          if (attempt !== recognition || settled) return;
          const text = event.results[event.resultIndex][0].transcript;
          if (text.trim()) finish(null, text);
          else finish(new Error(NO_SPEECH));
        };
        attempt.onend = () => {
          if (attempt === recognition) finish(new Error(NO_SPEECH));
        };
        attempt.onerror = (event) => {
          if (attempt !== recognition || settled) return;
          if (event.error === "language-not-supported" && language === "en-NG") {
            start("en-US");
          } else if (event.error === "no-speech") {
            finish(new Error(NO_SPEECH));
          } else {
            finish(new Error("I could not use the microphone. You can use the controls below."));
          }
        };
        attempt.start();
      } catch {
        finish(new Error("I could not start the microphone. You can use the controls below."));
      }
    }
    start("en-NG");
  });
}
