// Records the noise with the microphone using MediaRecorder.

export const MAX_SECONDS = 30;

export function canRecord(): boolean {
  return typeof MediaRecorder !== "undefined" && !!navigator.mediaDevices?.getUserMedia;
}

function pickMimeType(): string | undefined {
  const types = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"];
  return types.find((t) => MediaRecorder.isTypeSupported(t));
}

export function extensionFor(type: string): string {
  if (type.includes("mp4")) return "m4a";
  if (type.includes("ogg")) return "ogg";
  if (type.includes("wav")) return "wav";
  return "webm";
}

export class NoiseRecorder {
  private recorder: MediaRecorder | null = null;
  private stream: MediaStream | null = null;
  private chunks: Blob[] = [];
  private timer: number | undefined;
  private started = 0;

  constructor(
    private onTick: (seconds: number) => void,
    private onDone: (recording: Blob) => void,
  ) {}

  get recording(): boolean {
    return this.recorder?.state === "recording";
  }

  async start(): Promise<void> {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const mimeType = pickMimeType();
    this.recorder = new MediaRecorder(this.stream, mimeType ? { mimeType } : undefined);
    this.chunks = [];
    this.recorder.ondataavailable = (e) => {
      if (e.data.size > 0) this.chunks.push(e.data);
    };
    this.recorder.onstop = () => {
      const type = this.recorder?.mimeType || mimeType || "audio/webm";
      this.stream?.getTracks().forEach((t) => t.stop());
      this.onDone(new Blob(this.chunks, { type }));
    };
    this.recorder.start();
    this.started = performance.now();
    this.timer = window.setInterval(() => {
      const seconds = (performance.now() - this.started) / 1000;
      this.onTick(seconds);
      if (seconds >= MAX_SECONDS) this.stop();
    }, 200);
  }

  stop(): void {
    window.clearInterval(this.timer);
    if (this.recording) this.recorder?.stop();
  }
}
