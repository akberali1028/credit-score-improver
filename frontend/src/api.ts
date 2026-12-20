import type { Analysis, AnalyzeResponse, ChatRequest, ChatResponse, CreditReport, ExtractResponse } from "./types";

async function call<T>(path: string, init: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new Error("Can't reach the server. Check that the backend is running.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    // FastAPI validation errors come as a list; our own errors as a string.
    throw new Error(typeof detail === "string" ? detail : "Something went wrong. Please try again.");
  }
  return response.json();
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export function extractReport(file: Blob, name: string) {
  const form = new FormData();
  form.append("file", file, name);
  return call<ExtractResponse>("/api/report/extract", { method: "POST", body: form });
}

export async function fetchSample(): Promise<Blob> {
  const response = await fetch("/api/sample").catch(() => null);
  if (!response?.ok) throw new Error("Couldn't load the sample report.");
  return response.blob();
}

export const analyzeReport = (report: CreditReport) => call<AnalyzeResponse>("/api/report/analyze", json({ report }));

export const askWhatIf = (body: ChatRequest) => call<ChatResponse>("/api/report/chat", json(body));
export const saveAnalysis = (report: CreditReport, analysis: Analysis) =>
  call<{ id: string }>("/api/analyses", json({ report, analysis }));
