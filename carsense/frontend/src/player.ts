// One shared <audio> element so only one reference clip plays at a time.

const audio = new Audio();
let current: HTMLButtonElement | null = null;

function reset(): void {
  if (current) {
    current.classList.remove("playing");
    current.setAttribute("aria-pressed", "false");
  }
  current = null;
}

audio.addEventListener("ended", reset);
audio.addEventListener("pause", reset);

export function togglePlay(button: HTMLButtonElement, url: string): void {
  if (current === button && !audio.paused) {
    audio.pause();
    return;
  }
  audio.pause();
  audio.src = url;
  current = button;
  button.classList.add("playing");
  button.setAttribute("aria-pressed", "true");
  audio.play().catch(reset);
}

export function stopPlayback(): void {
  audio.pause();
}
