import { h, percent } from "./dom.ts";
import type { DiagnoseResponse, Diagnosis, Part, WarningDetail } from "./types.ts";

function youtubeId(url: string): string | null {
  const m = url.match(/(?:youtube\.com\/(?:watch\?v=|embed\/)|youtu\.be\/)([\w-]{11})/);
  return m ? m[1] : null;
}

function renderVideo(part: Part): HTMLElement | null {
  const url = part.video;
  if (!url) return null;
  const id = youtubeId(url);
  if (id) {
    return h("div", { class: "video" },
      h("iframe", {
        src: `https://www.youtube-nocookie.com/embed/${id}`,
        title: `${part.name} repair video`,
        loading: "lazy",
        allowfullscreen: true,
        allow: "encrypted-media; picture-in-picture",
      }));
  }
  if (/\.(mp4|webm|ogg)$/i.test(url)) {
    return h("video", { class: "video", controls: true, preload: "metadata", src: url });
  }
  return h("p", {}, h("a", { href: url, target: "_blank", rel: "noopener" },
    `Watch a ${part.name.toLowerCase()} repair video`));
}

function renderPart(part: Part): HTMLElement {
  return h(
    "div",
    { class: "part" },
    part.images.length
      ? h("img", { src: part.images[0], alt: part.name, loading: "lazy" })
      : h("div", { class: "img-placeholder", "aria-hidden": "true" }, part.name),
    h("div", { class: "part-info" },
      h("h4", {}, part.name),
      part.description ? h("p", {}, part.description) : null,
      h("p", { class: "cost" }, "Typical repair cost: ",
        h("strong", {}, part.cost_range ?? part.cost_level)),
      renderVideo(part)),
  );
}

function list(title: string, items: string[], cls: string): HTMLElement | null {
  if (!items.length) return null;
  return h("div", { class: cls }, h("h5", {}, title), h("ul", {}, items.map((t) => h("li", {}, t))));
}

function renderDiagnosis(d: Diagnosis, index: number): HTMLElement {
  const urgency = d.urgency.toLowerCase();
  return h(
    "article",
    { class: `diagnosis ${index === 0 ? "top" : ""} urgency-${urgency}` },
    h("header", {},
      h("div", {},
        h("span", { class: `badge kind-${d.kind}` }, d.kind === "fired" ? "Likely" : "Possible"),
        h("span", { class: `badge urgency urgency-${urgency}` }, `${d.urgency} urgency`)),
      h("h3", {}, d.problem),
      h("div", { class: "confidence", role: "meter", "aria-valuemin": 0, "aria-valuemax": 100,
        "aria-valuenow": Math.round(d.confidence * 100), "aria-label": "Confidence" },
        h("div", { class: "bar" }, h("span", { style: `width:${percent(d.confidence)}` })),
        h("span", {}, `${percent(d.confidence)} confidence`))),
    h("dl", { class: "facts" },
      h("div", {}, h("dt", {}, "Safe to drive?"), h("dd", {}, d.safe)),
      h("div", {}, h("dt", {}, "Repair cost"), h("dd", {}, d.cost)),
      h("div", {}, h("dt", {}, "Part"), h("dd", {}, d.part.name))),
    renderPart(d.part),
    h("details", { class: "why", open: index === 0 },
      h("summary", {}, "Why CarSense thinks this"),
      h("p", {}, d.explanation.summary),
      list("Because", d.explanation.because, "because"),
      list("Not confirmed", d.explanation.missing, "missing"),
      list("Your recording", d.explanation.notes, "notes"),
      h("p", { class: "rule" }, `Rule ${d.rule_id}`)),
  );
}

function renderWarning(w: WarningDetail): HTMLElement {
  return h("div", { class: `warning warning-${w.code.toLowerCase()}`, role: "alert" },
    h("strong", {}, w.title), h("p", {}, w.text));
}

export function renderResults(
  root: HTMLElement,
  result: DiagnoseResponse,
  labels: Map<string, string>,
  onChange: () => void,
  onRestart: () => void,
): void {
  const answered = Object.entries(result.answers)
    .flatMap(([, v]) => (Array.isArray(v) ? v : [v]))
    .map((v) => labels.get(v) ?? v);
  const back = h("button", { type: "button", class: "btn btn-secondary" }, "Change answers");
  back.addEventListener("click", onChange);
  const restart = h("button", { type: "button", class: "link" }, "Start over");
  restart.addEventListener("click", onRestart);

  root.replaceChildren(
    h("section", { class: "results" },
      h("h2", {}, "Results"),
      result.warning_details.map(renderWarning),
      h("p", { class: "summary" }, result.summary),
      h("p", { class: "muted answered" }, "You said: ", answered.join(", ") || "nothing yet",
        result.audio
          ? `. Recording matched ${labels.get(result.audio.sound) ?? result.audio.sound} ` +
            `(${percent(result.audio.similarity)} similar).`
          : "."),
      result.diagnoses.map(renderDiagnosis),
      h("div", { class: "actions" }, back, restart)),
  );
  window.scrollTo({ top: 0, behavior: "smooth" });
}
