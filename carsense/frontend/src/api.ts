import type { AudioMatch, Answers, Clip, DiagnoseResponse, Health, Question } from "./types.ts";

export class ApiError extends Error {
  constructor(message: string, public status: number, public errors: string[] = []) {
    super(message);
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, init);
  } catch {
    throw new ApiError("Cannot reach the CarSense server. Is it running?", 0);
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const message = body?.error ?? `Request failed (${res.status})`;
    throw new ApiError(message, res.status, body?.errors ?? []);
  }
  return body as T;
}

export const getQuestions = () => request<Question[]>("/api/questions");
export const getClips = () => request<Clip[]>("/api/clips");
export const getHealth = () => request<Health>("/api/health");

export function matchRecording(recording: Blob, filename: string): Promise<AudioMatch> {
  const form = new FormData();
  form.append("recording", recording, filename);
  return request<AudioMatch>("/api/match", { method: "POST", body: form });
}

export function diagnose(answers: Answers, audio: AudioMatch | null): Promise<DiagnoseResponse> {
  return request<DiagnoseResponse>("/api/diagnose", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(audio ? { answers, audio } : { answers }),
  });
}
