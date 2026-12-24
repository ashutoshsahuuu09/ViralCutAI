import type { EditingJob, Project, User, VideoAnalysis, VideoDetail } from "../types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const TOKEN_KEY = "viralcut_access_token";

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail ?? `Request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  register: (name: string, email: string, password: string) =>
    request<{ access_token: string; user: User }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ name, email, password }),
    }),
  login: (email: string, password: string) =>
    request<{ access_token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: () => request<User>("/api/auth/me"),
  projects: () => request<Project[]>("/api/projects"),
  createProject: (title: string) =>
    request<Project>("/api/projects", { method: "POST", body: JSON.stringify({ title }) }),
  deleteProject: (id: string) => request<void>(`/api/projects/${id}`, { method: "DELETE" }),
  project: (id: string) => request<Project>(`/api/projects/${id}`),
  uploadVideo: async (projectId: string, file: File, onProgress: (progress: number) => void) => {
    const form = new FormData();
    form.append("file", file);
    form.append("project_id", projectId);
    const token = getToken();
    return new Promise<{ video_id: string; job_id: string }>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_URL}/api/videos/upload`);
      if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
      };
      xhr.onerror = () => reject(new Error(`Upload request could not reach ${API_URL}. Check the backend connection and CORS for ${window.location.origin}.`));
      xhr.onabort = () => reject(new Error("Upload was cancelled before it finished."));
      xhr.onload = () => {
        let body: { detail?: string; video_id?: string; job_id?: string };
        try {
          body = JSON.parse(xhr.responseText || "{}");
        } catch {
          reject(new Error(`Upload failed (${xhr.status}): the server returned an invalid response.`));
          return;
        }
        if (xhr.status >= 200 && xhr.status < 300 && body.video_id && body.job_id) {
          resolve({ video_id: body.video_id, job_id: body.job_id });
        }
        else reject(new Error(body.detail ?? `Upload failed (${xhr.status})`));
      };
      xhr.send(form);
    });
  },
  job: (id: string) => request<EditingJob>(`/api/editing/jobs/${id}`),
  analysis: (videoId: string) => request<VideoAnalysis>(`/api/analysis/${videoId}`),
  reanalyze: (videoId: string, language: "auto" | "hi" = "auto") =>
    request<{ job_id: string }>(`/api/analysis/${videoId}?language=${language}`, { method: "POST" }),
  video: (videoId: string) => request<VideoDetail>(`/api/videos/${videoId}`),
  render: (videoId: string, style: string, aspectRatio: string) =>
    request<{ job_id: string }>("/api/editing/export", {
      method: "POST",
      body: JSON.stringify({ video_id: videoId, editing_style: style, aspect_ratio: aspectRatio }),
    }),
  preview: (jobId: string) => request<{ url: string }>(`/api/editing/jobs/${jobId}/preview`),
  download: (jobId: string) => request<{ url: string }>(`/api/editing/jobs/${jobId}/download`),
};
