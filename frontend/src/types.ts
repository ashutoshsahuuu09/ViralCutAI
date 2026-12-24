export type ProjectStatus = "created" | "uploading" | "uploaded" | "processing" | "ready" | "failed";

export interface Project {
  id: string;
  title: string;
  description?: string;
  status: ProjectStatus;
  created_at: string;
  updated_at: string;
  original_video_id?: string;
  editing_style?: string;
}

export interface User {
  id: string;
  name: string;
  email: string;
}

export interface VideoAnalysis {
  video_summary: string;
  transcription: string;
  best_moments: Array<{ start: number; end: number; reason: string }>;
  scene_analysis: Array<{ start: number; end: number }>;
  transcript_segments: Array<{ start: number; end: number; text: string }>;
  suggested_hooks: string[];
  engagement_score: number;
  recommendations: string[];
}

export interface VideoDetail {
  id: string;
  filename: string;
  duration: number | null;
  resolution: string | null;
  latest_job_id: string | null;
  url: string;
}

export interface EditingJob {
  id: string;
  status: string;
  progress: number;
  current_stage: string;
  error_message?: string;
}
