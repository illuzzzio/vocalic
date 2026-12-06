class Pcm16Worklet extends AudioWorkletProcessor {
  constructor() {
    super();
    this.samplesPerChunk = Math.round(sampleRate * 0.05);
    this.pending = new Int16Array(this.samplesPerChunk);
    this.offset = 0;
    this.energy = 0;
  }

  process(inputs) {
    const channel = inputs[0]?.[0];
    if (!channel) return true;

    for (const sample of channel) {
      const clipped = Math.max(-1, Math.min(1, sample));
      this.energy += clipped * clipped;
      this.pending[this.offset++] = clipped < 0 ? clipped * 0x8000 : clipped * 0x7fff;
      if (this.offset === this.samplesPerChunk) {
        const frame = this.pending;
        const rms = Math.sqrt(this.energy / frame.length);
        this.port.postMessage({ audio: frame.buffer, rms }, [frame.buffer]);
        this.pending = new Int16Array(this.samplesPerChunk);
        this.offset = 0;
        this.energy = 0;
      }
    }

    return true;
  }
}

registerProcessor("pcm16-worklet", Pcm16Worklet);
