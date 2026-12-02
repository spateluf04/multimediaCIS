// Shapes returned by the Flask API. See docs/http-api.md.

export interface Option {
  id: string;
  label: string;
  hint?: string;
}

export interface Question {
  id: string;
  text: string;
  select: "single" | "multi";
  options: Option[];
}

export interface Clip {
  id: string;
  sound: string;
  label: string;
  url: string;
  description: string;
  owner: string;
  source_url: string;
  license: string;
}

export type Answers = Record<string, string | string[]>;

export interface AudioMatch {
  sound: string;
  similarity: number;
}

export interface Condition {
  fact: string;
  is?: string;
  any?: string[];
  not?: string;
}

export interface Part {
  id: string;
  name: string;
  cost_level: string;
  description: string;
  images: string[];
  video: string | null;
  cost_range: string | null;
}

export interface Explanation {
  summary: string;
  because: string[];
  missing: string[];
  notes: string[];
  advice: string;
}

export type Urgency = "Low" | "Medium" | "High" | "Critical";

export interface Diagnosis {
  rule_id: string;
  problem: string;
  part_id: string;
  urgency: Urgency;
  safe: string;
  cost: string;
  confidence: number;
  kind: "fired" | "partial";
  matched: Condition[];
  missing: Condition[];
  notes: string[];
  part: Part;
  explanation: Explanation;
}

export interface WarningDetail {
  code: string;
  title: string;
  text: string;
}

export interface DiagnoseResponse {
  diagnoses: Diagnosis[];
  warnings: string[];
  warning_details: WarningDetail[];
  uncertain: boolean;
  summary: string;
  answers: Answers;
  audio: AudioMatch | null;
}

export interface Health {
  status: string;
  rules: number;
  audio_matching: boolean;
}
