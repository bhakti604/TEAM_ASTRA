// Records the microphone and returns 16 kHz mono 16-bit WAV.
// Browsers record WebM/Opus (Chrome) or Ogg (Firefox); Gemini does not accept WebM, so we decode
// the recording with the Web Audio API and re-encode it as WAV in the browser.

const TARGET_RATE = 16000;
const MAX_SECONDS = 120;

export class VoiceRecorder {
  private recorder: MediaRecorder | null = null;
  private chunks: Blob[] = [];
  private stream: MediaStream | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private meter: AudioContext | null = null;

  static supported(): boolean {
    return typeof window !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined";
  }

  /** `onLevel` gets the loudness (0..1) about ten times a second, for the wave on the recording screen. */
  async start(onAutoStop?: () => void, onLevel?: (level: number) => void): Promise<void> {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    this.chunks = [];
    this.recorder = new MediaRecorder(this.stream);
    this.recorder.ondataavailable = (e) => e.data.size && this.chunks.push(e.data);
    this.recorder.start();
    this.timer = setTimeout(() => onAutoStop?.(), MAX_SECONDS * 1000);
    if (onLevel) this.watchLevel(onLevel);
  }

  private watchLevel(onLevel: (level: number) => void) {
    try {
      const ctx = new AudioContext();
      const a = ctx.createAnalyser();
      a.fftSize = 512;
      ctx.createMediaStreamSource(this.stream!).connect(a);
      const buf = new Uint8Array(a.fftSize);
      this.meter = ctx;
      const tick = () => {
        if (ctx.state === "closed") return;
        a.getByteTimeDomainData(buf);
        const rms = Math.sqrt(buf.reduce((s, v) => s + ((v - 128) / 128) ** 2, 0) / buf.length);
        onLevel(Math.min(1, rms * 5));
        setTimeout(tick, 100);
      };
      tick();
    } catch {
      /* the wave is decoration; recording goes on without it */
    }
  }
  private closeMeter() {
    void this.meter?.close().catch(() => {});
    this.meter = null;
  }

  async stop(): Promise<Blob> {
    const rec = this.recorder;
    if (!rec) throw new Error("not recording");
    if (this.timer) clearTimeout(this.timer);
    this.closeMeter();
    const done = new Promise<void>((resolve) => (rec.onstop = () => resolve()));
    rec.stop();
    await done;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.recorder = null;
    const raw = new Blob(this.chunks, { type: rec.mimeType || "audio/webm" });
    return toWav(raw);
  }

  cancel(): void {
    if (this.timer) clearTimeout(this.timer);
    this.closeMeter();
    try {
      this.recorder?.stop();
    } catch {
      /* already stopped */
    }
    this.stream?.getTracks().forEach((t) => t.stop());
    this.recorder = null;
  }
}

async function toWav(blob: Blob): Promise<Blob> {
  const ctx = new AudioContext();
  try {
    const decoded = await ctx.decodeAudioData(await blob.arrayBuffer());
    // Mix to mono
    const mono = new Float32Array(decoded.length);
    for (let ch = 0; ch < decoded.numberOfChannels; ch++) {
      const data = decoded.getChannelData(ch);
      for (let i = 0; i < data.length; i++) mono[i] += data[i] / decoded.numberOfChannels;
    }
    // Resample to 16 kHz with an OfflineAudioContext
    const frames = Math.ceil((mono.length * TARGET_RATE) / decoded.sampleRate);
    const offline = new OfflineAudioContext(1, frames, TARGET_RATE);
    const buf = offline.createBuffer(1, mono.length, decoded.sampleRate);
    buf.copyToChannel(mono, 0);
    const src = offline.createBufferSource();
    src.buffer = buf;
    src.connect(offline.destination);
    src.start();
    const rendered = await offline.startRendering();
    return encodeWav(rendered.getChannelData(0), TARGET_RATE);
  } finally {
    void ctx.close();
  }
}

function encodeWav(samples: Float32Array, rate: number): Blob {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const write = (offset: number, s: string) => {
    for (let i = 0; i < s.length; i++) view.setUint8(offset + i, s.charCodeAt(i));
  };
  write(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  write(8, "WAVE");
  write(12, "fmt ");
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true); // byte rate
  view.setUint16(32, 2, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  write(36, "data");
  view.setUint32(40, samples.length * 2, true);
  let offset = 44;
  for (let i = 0; i < samples.length; i++, offset += 2) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Blob([buffer], { type: "audio/wav" });
}
