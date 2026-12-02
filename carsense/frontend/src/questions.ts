import { matchRecording } from "./api.ts";
import { h, percent } from "./dom.ts";
import { togglePlay } from "./player.ts";
import { MAX_SECONDS, NoiseRecorder, canRecord, extensionFor } from "./recorder.ts";
import type { AudioMatch, Answers, Clip, Health, Question } from "./types.ts";

export interface Recording {
  blob: Blob;
  url: string;
  name: string;
  status: "matching" | "matched" | "error";
  match: AudioMatch | null;
  error?: string;
}

export interface QuestionState {
  questions: Question[];
  clips: Clip[];
  health: Health;
  answers: Answers;
  recording: Recording | null;
}

const MAX_UPLOAD_MB = 10;

function selected(state: QuestionState, q: Question): string[] {
  const value = state.answers[q.id];
  if (value === undefined) return [];
  return Array.isArray(value) ? value : [value];
}

function setAnswer(state: QuestionState, q: Question, optionId: string, checked: boolean): void {
  if (q.select === "single") {
    state.answers[q.id] = optionId;
    return;
  }
  const current = new Set(selected(state, q));
  if (checked) current.add(optionId);
  else current.delete(optionId);
  state.answers[q.id] = [...current];
}

function clipButtons(clips: Clip[], label: string): HTMLElement {
  return h(
    "div",
    { class: "clips", role: "group", "aria-label": `Example ${label} sounds` },
    h("span", { class: "clips-label" }, "Hear:"),
    clips.map((clip, i) => {
      const button = h(
        "button",
        {
          type: "button",
          class: "clip",
          title: `${clip.description} (by ${clip.owner}, ${clip.license})`,
          "aria-pressed": "false",
        },
        `▶ ${i + 1}`,
      );
      button.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        togglePlay(button, clip.url);
      });
      return button;
    }),
  );
}

function renderQuestion(state: QuestionState, q: Question, index: number): HTMLElement {
  const chosen = new Set(selected(state, q));
  const inputType = q.select === "single" ? "radio" : "checkbox";
  const clipsBySound = new Map<string, Clip[]>();
  if (q.id === "sound") {
    for (const clip of state.clips) {
      clipsBySound.set(clip.sound, [...(clipsBySound.get(clip.sound) ?? []), clip]);
    }
  }
  return h(
    "fieldset",
    { class: "question", id: `q-${q.id}` },
    h("legend", {}, h("span", { class: "step" }, String(index + 1)), q.text),
    h(
      "div",
      { class: `options ${q.id === "sound" ? "options-sound" : ""}` },
      q.options.map((opt) => {
        const input = h("input", {
          type: inputType,
          name: q.id,
          value: opt.id,
          checked: chosen.has(opt.id),
        });
        input.addEventListener("change", () => {
          setAnswer(state, q, opt.id, input.checked);
          document.getElementById("form-error")?.replaceChildren();
        });
        const clips = clipsBySound.get(opt.id);
        return h(
          "div",
          { class: "option" },
          h(
            "label",
            {},
            input,
            h("span", { class: "option-text" }, h("strong", {}, opt.label),
              opt.hint ? h("small", {}, opt.hint) : null),
          ),
          clips?.length ? clipButtons(clips, opt.label) : null,
        );
      }),
    ),
  );
}

function renderRecording(state: QuestionState, rerender: () => void): HTMLElement {
  const section = h("section", { class: "question recording", id: "recording" });
  const title = h("h2", {}, h("span", { class: "step" }, String(state.questions.length + 1)),
    "Record or upload the noise ", h("span", { class: "optional" }, "(optional)"));
  section.append(title);

  if (!state.health.audio_matching) {
    section.append(h("p", { class: "muted" },
      "Sound matching is not available on this server right now. You can still get a " +
      "diagnosis from your answers."));
    return section;
  }

  section.append(h("p", { class: "muted" },
    `Hold your phone near the noise for 5 to ${MAX_SECONDS} seconds, or upload a recording. ` +
    "CarSense compares it with the reference sounds; it supports your answers but never " +
    "overrides them."));

  const handleBlob = async (blob: Blob, name: string) => {
    if (state.recording) URL.revokeObjectURL(state.recording.url);
    if (blob.size > MAX_UPLOAD_MB * 1024 * 1024) {
      state.recording = { blob, name, url: "", status: "error", match: null,
        error: `That file is over ${MAX_UPLOAD_MB} MB. Try a shorter recording.` };
      rerender();
      return;
    }
    state.recording = { blob, name, url: URL.createObjectURL(blob), status: "matching",
      match: null };
    rerender();
    try {
      const match = await matchRecording(blob, name);
      if (state.recording?.blob === blob) state.recording = { ...state.recording, match,
        status: "matched" };
    } catch (err) {
      if (state.recording?.blob === blob) state.recording = { ...state.recording,
        status: "error", error: (err as Error).message };
    }
    rerender();
  };

  const controls = h("div", { class: "record-controls" });
  if (canRecord()) {
    const status = h("span", { class: "rec-status", "aria-live": "polite" });
    const button = h("button", { type: "button", class: "btn btn-record" }, "● Record");
    const recorder = new NoiseRecorder(
      (s) => { status.textContent = `Recording… ${s.toFixed(0)} s`; },
      (blob) => {
        button.textContent = "● Record";
        button.classList.remove("active");
        status.textContent = "";
        void handleBlob(blob, `recording.${extensionFor(blob.type)}`);
      },
    );
    button.addEventListener("click", async () => {
      if (recorder.recording) {
        recorder.stop();
        return;
      }
      try {
        await recorder.start();
        button.textContent = "■ Stop";
        button.classList.add("active");
        status.textContent = "Recording… 0 s";
      } catch {
        status.textContent = "Microphone not available. You can upload a file instead.";
      }
    });
    controls.append(button, status);
  }

  const file = h("input", { type: "file", accept: "audio/*,video/mp4,.m4a,.mp3,.wav,.webm",
    id: "upload", class: "visually-hidden" });
  file.addEventListener("change", () => {
    const f = file.files?.[0];
    if (f) void handleBlob(f, f.name);
  });
  controls.append(h("label", { for: "upload", class: "btn btn-secondary" }, "Upload a file"), file);
  section.append(controls);

  const rec = state.recording;
  if (rec) {
    const result = h("div", { class: `rec-result ${rec.status}` });
    if (rec.url) result.append(h("audio", { controls: true, src: rec.url }));
    if (rec.status === "matching") result.append(h("p", {}, "Comparing with the reference sounds…"));
    if (rec.status === "matched" && rec.match) {
      const label = state.questions.find((q) => q.id === "sound")?.options
        .find((o) => o.id === rec.match!.sound)?.label ?? rec.match.sound;
      result.append(h("p", {}, "Closest reference sound: ", h("strong", {}, label),
        ` (${percent(rec.match.similarity)} similar)`));
    }
    if (rec.status === "error") result.append(h("p", { class: "error" }, rec.error ?? "Error"));
    const remove = h("button", { type: "button", class: "link" }, "Remove recording");
    remove.addEventListener("click", () => {
      if (state.recording?.url) URL.revokeObjectURL(state.recording.url);
      state.recording = null;
      rerender();
    });
    result.append(remove);
    section.append(result);
  }
  return section;
}

export function renderQuestions(
  root: HTMLElement,
  state: QuestionState,
  onSubmit: () => Promise<void>,
): void {
  let recordingSection: HTMLElement;
  const rerenderRecording = () => {
    const next = renderRecording(state, rerenderRecording);
    recordingSection.replaceWith(next);
    recordingSection = next;
  };
  recordingSection = renderRecording(state, rerenderRecording);

  const error = h("div", { id: "form-error", class: "error", role: "alert" });
  const submit = h("button", { type: "submit", class: "btn btn-primary" }, "Diagnose");
  const form = h(
    "form",
    { class: "questions", novalidate: true },
    h("p", { class: "intro" },
      "Answer what you can and skip what you are not sure about. Use the ▶ buttons to " +
      "compare the noise with real recordings."),
    state.questions.map((q, i) => renderQuestion(state, q, i)),
    recordingSection,
    error,
    h("div", { class: "actions" }, submit),
  );
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.answers.sound) {
      error.textContent = "Pick what the noise sounds like first.";
      document.getElementById("q-sound")?.scrollIntoView({ behavior: "smooth" });
      return;
    }
    if (state.recording?.status === "matching") {
      error.textContent = "Still comparing your recording, one moment…";
      return;
    }
    submit.disabled = true;
    submit.textContent = "Diagnosing…";
    try {
      await onSubmit();
    } catch (err) {
      error.textContent = (err as Error).message;
      submit.disabled = false;
      submit.textContent = "Diagnose";
    }
  });
  root.replaceChildren(form);
}
