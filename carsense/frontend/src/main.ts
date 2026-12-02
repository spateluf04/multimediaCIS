import "./style.css";
import { diagnose, getClips, getHealth, getQuestions } from "./api.ts";
import { h } from "./dom.ts";
import { stopPlayback } from "./player.ts";
import { renderQuestions, type QuestionState } from "./questions.ts";
import { renderResults } from "./results.ts";

const root = document.getElementById("app")!;

function showError(message: string, retry: () => void): void {
  const button = h("button", { type: "button", class: "btn btn-secondary" }, "Try again");
  button.addEventListener("click", retry);
  root.replaceChildren(h("div", { class: "warning", role: "alert" },
    h("strong", {}, "Something went wrong"), h("p", {}, message), button));
}

async function start(): Promise<void> {
  root.replaceChildren(h("p", { class: "muted" }, "Loading…"));
  let state: QuestionState;
  try {
    const [questions, clips, health] = await Promise.all([getQuestions(), getClips(), getHealth()]);
    state = { questions, clips, health, answers: {}, recording: null };
  } catch (err) {
    showError((err as Error).message, start);
    return;
  }
  const labels = new Map(state.questions.flatMap((q) => q.options.map((o) => [o.id, o.label])));

  const showQuestions = () => {
    renderQuestions(root, state, async () => {
      stopPlayback();
      const audio = state.recording?.status === "matched" ? state.recording.match : null;
      const result = await diagnose(state.answers, audio);
      renderResults(root, result, labels, showQuestions, restart);
    });
    window.scrollTo({ top: 0 });
  };
  const restart = () => {
    if (state.recording?.url) URL.revokeObjectURL(state.recording.url);
    state.answers = {};
    state.recording = null;
    showQuestions();
  };
  showQuestions();
}

void start();
