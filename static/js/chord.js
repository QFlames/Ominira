const CHORD_WINDOW = 300;
const captureArea = document.createElement("dialog");
captureArea.className = "chord-capture";
captureArea.setAttribute("aria-labelledby", "chord-title");
captureArea.innerHTML = `
  <div class="capture-content">
    <p id="chord-title">Tap your six chords</p>
    <p class="keyboard-note">Desktop testing only: use keys 1 to 4.</p>
    <div class="chord-pulse" aria-hidden="true"></div>
    <button type="button">Cancel</button>
  </div>`;
document.body.append(captureArea);

function vibrate(pattern) {
  try {
    navigator.vibrate?.(pattern);
  } catch {
    // The visual pulse still works when vibration is unavailable.
  }
}

function feedback() {
  vibrate(30);
  const pulse = captureArea.querySelector(".chord-pulse");
  pulse.classList.remove("pulsing");
  void pulse.offsetWidth;
  pulse.classList.add("pulsing");
}

export function captureChord(signal) {
  return new Promise((resolve, reject) => {
    const listeners = new AbortController();
    const options = { signal: listeners.signal };
    let firstTouch;
    let maximum = 0;

    function finish(value) {
      listeners.abort();
      signal?.removeEventListener("abort", cancel);
      feedback();
      resolve(value);
    }

    function cancel() {
      listeners.abort();
      signal?.removeEventListener("abort", cancel);
      reject(new DOMException("Chord capture cancelled.", "AbortError"));
    }

    if (signal?.aborted) return cancel();
    signal?.addEventListener("abort", cancel, { once: true });

    captureArea.addEventListener("touchstart", (event) => {
      if (event.target.closest("button")) return;
      event.preventDefault();
      firstTouch ??= event.timeStamp;
      if (event.timeStamp - firstTouch <= CHORD_WINDOW) {
        maximum = Math.min(4, Math.max(maximum, event.touches.length));
      }
    }, { ...options, passive: false });

    captureArea.addEventListener("touchend", (event) => {
      if (event.touches.length === 0 && maximum) {
        if (event.cancelable) event.preventDefault();
        finish(maximum);
      }
    }, { ...options, passive: false });

    captureArea.addEventListener("touchcancel", () => {
      firstTouch = undefined;
      maximum = 0;
    }, options);

    captureArea.addEventListener("keydown", (event) => {
      if (!event.repeat && !event.ctrlKey && !event.altKey && !event.metaKey &&
          firstTouch === undefined && /^[1-4]$/.test(event.key)) {
        event.preventDefault();
        finish(Number(event.key));
      }
    }, options);
  });
}

export async function captureChordSequence(count = 6) {
  const controller = new AbortController();
  const options = { signal: controller.signal };
  const cancelButton = captureArea.querySelector("button");
  captureArea.showModal();
  captureArea.addEventListener("cancel", (event) => {
    event.preventDefault();
    controller.abort();
  }, options);
  cancelButton.addEventListener("click", () => controller.abort(), options);

  try {
    const sequence = [];
    for (let index = 0; index < count; index++) {
      sequence.push(await captureChord(controller.signal));
    }
    const pulse = captureArea.querySelector(".chord-pulse");
    await Promise.allSettled(pulse.getAnimations().map((animation) => animation.finished));
    if (controller.signal.aborted) {
      throw new DOMException("Chord capture cancelled.", "AbortError");
    }
    vibrate([30, 45, 30]);
    return sequence;
  } finally {
    controller.abort();
    captureArea.close();
  }
}
