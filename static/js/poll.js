export function poll(task, milliseconds) {
  async function tick() {
    try {
      await task();
    } finally {
      setTimeout(tick, milliseconds);
    }
  }

  void tick();
}
