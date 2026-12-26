// Runs beside the page: hands over the sound of the microphone in small pieces.
registerProcessor('capture', class extends AudioWorkletProcessor {
  piece = new Float32Array(1024);
  used = 0;

  process([[input]]) {
    for (const sample of input ?? []) {
      this.piece[this.used++] = sample;
      if (this.used === this.piece.length) {
        this.port.postMessage(this.piece);
        this.used = 0;
      }
    }
    return true;
  }
});
