// Every call to our API goes through this file.

export type ProblemSummary = {
  slug: string;
  title: string;
  difficulty: string;
  points: number;
  progress: "solved" | "attempted" | null;
  submissions: number;
  accepted_percent: number | null;
};

export type Language = { id: string; name: string; editor: string; starter: string };

export type ActiveDay = { day: string; submissions: number };

export type Profile = {
  email: string;
  points: number;
  levels: { level: string; solved: number; total: number }[];
  submissions: number;
  accepted: number;
  streak: number;
  today: string;
  active_days: ActiveDay[];
};

export type Problem = Omit<ProblemSummary, "progress" | "submissions" | "accepted_percent"> & {
  statement: string;
  time_limit_ms: number;
  memory_limit_mb: number;
  samples: { input: string; expected_output: string }[];
};

export type SubmissionSummary = {
  id: number;
  problem_slug: string;
  problem_title: string;
  language: string;
  status: "queued" | "running" | "done";
  verdict: string | null;
  runtime_ms: number | null;
  passed_tests: number | null;
  total_tests: number | null;
  created_at: string;
};

export type SampleResult = { verdict: string; output: string; error: string; runtime_ms: number };

export type Submission = SubmissionSummary & {
  source_code: string;
  samples_only: boolean;
  sample_results: SampleResult[] | null;
  failed_test: number | null;
  compile_error: string | null;
  finished_at: string | null;
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

const TOKEN_KEY = "code-judge-token";
export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const saveToken = (token: string) => localStorage.setItem(TOKEN_KEY, token);
export const clearToken = () => localStorage.removeItem(TOKEN_KEY);

async function request<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(0, "Can't reach the server. Check that it is running, then try again.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, errorMessage(response.status, data));
  return data as T;
}

function errorMessage(status: number, data: { detail?: unknown } | null): string {
  if (typeof data?.detail === "string") return data.detail;
  if (Array.isArray(data?.detail)) {
    // FastAPI lists what was wrong with the input as [{ msg: "..." }].
    return data.detail.map((item) => String(item.msg).replace("Value error, ", "")).join(". ");
  }
  return status >= 500
    ? "The server had a problem. Try again in a moment."
    : `Request failed (${status}).`;
}

export const api = {
  register: (email: string, password: string) => request("/auth/register", { email, password }),
  login: (email: string, password: string) =>
    request<{ access_token: string }>("/auth/login", { email, password }),
  problems: (signal?: AbortSignal) => request<ProblemSummary[]>("/problems", undefined, signal),
  problem: (slug: string, signal?: AbortSignal) =>
    request<Problem>(`/problems/${encodeURIComponent(slug)}`, undefined, signal),
  languages: (signal?: AbortSignal) => request<Language[]>("/languages", undefined, signal),
  profile: (signal?: AbortSignal) =>
    request<Profile>(`/profile?utc_offset=${-new Date().getTimezoneOffset()}`, undefined, signal),
  submit: (problem_slug: string, language: string, source_code: string, samples_only: boolean) =>
    request<{ id: number }>("/submissions", { problem_slug, language, source_code, samples_only }),
  submission: (id: number, signal?: AbortSignal) =>
    request<Submission>(`/submissions/${id}`, undefined, signal),
  problemSubmissions: (slug: string, signal?: AbortSignal) =>
    request<SubmissionSummary[]>(
      `/submissions?problem=${encodeURIComponent(slug)}`,
      undefined,
      signal,
    ),
  submissions: (before?: number, signal?: AbortSignal) =>
    request<SubmissionSummary[]>(
      `/submissions${before ? `?before=${before}` : ""}`,
      undefined,
      signal,
    ),
};
