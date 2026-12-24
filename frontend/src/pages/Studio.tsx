import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Check, Download, Eye, FileVideo2, Film, LoaderCircle, RotateCw, Sparkles, WandSparkles } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api } from "../services/api";

const STYLES = ["Talking Head", "Podcast", "Educational", "Storytelling", "Cinematic", "High-Energy", "Minimal Professional"];
const RATIOS = ["9:16", "16:9", "1:1"];

function formatTime(seconds: number) {
  return `${Math.floor(seconds / 60).toString().padStart(2, "0")}:${Math.floor(seconds % 60).toString().padStart(2, "0")}`;
}

export default function Studio() {
  const { projectId = "" } = useParams();
  const [search, setSearch] = useSearchParams();
  const projectQuery = useQuery({ queryKey: ["project", projectId], queryFn: () => api.project(projectId) });
  const videoId = search.get("video") ?? projectQuery.data?.original_video_id ?? null;
  const [style, setStyle] = useState(STYLES[0]);
  const [ratio, setRatio] = useState(RATIOS[0]);
  const [renderError, setRenderError] = useState("");
  const [renderJob, setRenderJob] = useState(() => search.get("render") ?? "");
  const [previewMode, setPreviewMode] = useState<"source" | "rendered">("source");
  const [analysisError, setAnalysisError] = useState("");
  const videoQuery = useQuery({ queryKey: ["video", videoId], queryFn: () => api.video(videoId!), enabled: Boolean(videoId) });
  const jobId = search.get("job") ?? videoQuery.data?.latest_job_id ?? null;
  const jobQuery = useQuery({ queryKey: ["job", jobId], queryFn: () => api.job(jobId!), enabled: Boolean(jobId), refetchInterval: (query) => ["completed", "failed"].includes(query.state.data?.status ?? "") ? false : 2500 });
  const renderQuery = useQuery({ queryKey: ["job", renderJob], queryFn: () => api.job(renderJob), enabled: Boolean(renderJob), refetchInterval: (query) => ["completed", "failed"].includes(query.state.data?.status ?? "") ? false : 2500 });
  const renderPreviewQuery = useQuery({ queryKey: ["render-preview", renderJob], queryFn: () => api.preview(renderJob), enabled: Boolean(renderJob) && renderQuery.data?.status === "completed" });
  const analysisQuery = useQuery({ queryKey: ["analysis", videoId], queryFn: () => api.analysis(videoId!), enabled: Boolean(videoId), retry: false });
  const job = jobQuery.data;
  const busy = videoQuery.isLoading || jobQuery.isLoading || Boolean(job && !["completed", "failed"].includes(job.status));
  const renderBusy = Boolean(renderJob && renderQuery.isLoading) || Boolean(renderQuery.data && !["completed", "failed"].includes(renderQuery.data.status));

  useEffect(() => {
    if (job?.status === "completed" && videoId) analysisQuery.refetch();
  }, [job?.status]);

  useEffect(() => {
    if (renderPreviewQuery.data?.url) setPreviewMode("rendered");
  }, [renderPreviewQuery.data?.url]);

  async function exportVideo() {
    if (!videoId) return;
    setRenderError("");
    setPreviewMode("source");
    try {
      const result = await api.render(videoId, style, ratio);
      setRenderJob(result.job_id);
      setSearch((current) => {
        const next = new URLSearchParams(current);
        next.set("render", result.job_id);
        return next;
      });
    } catch (error) {
      setRenderError(error instanceof Error ? error.message : "Render could not be started.");
    }
  }

  async function downloadVideo() {
    if (!renderJob) return;
    setRenderError("");
    try {
      const { url } = await api.download(renderJob);
      window.location.assign(url);
    } catch (error) {
      setRenderError(error instanceof Error ? error.message : "The export download could not be started.");
    }
  }

  async function retryAnalysis(language: "auto" | "hi" = "auto") {
    if (!videoId) return;
    setAnalysisError("");
    try {
      const { job_id } = await api.reanalyze(videoId, language);
      setSearch({ video: videoId, job: job_id });
    } catch (error) {
      setAnalysisError(error instanceof Error ? error.message : "Analysis could not be restarted.");
    }
  }

  const duration = videoQuery.data?.duration ?? 0;
  const previewUrl = previewMode === "rendered" ? renderPreviewQuery.data?.url : videoQuery.data?.url;
  const scenes = analysisQuery.data?.scene_analysis ?? [];
  const timelineScenes = scenes.length ? scenes : duration ? [{ start: 0, end: duration }] : [];

  return <div className="studio-page">
    <div className="studio-heading"><Link to="/app" className="back-link"><ArrowLeft size={15} /> Projects</Link><div className="studio-heading-main"><div><span className="section-kicker">VIDEO STUDIO</span><h1>{projectQuery.data?.title ?? "Your edit"}</h1></div><span className={`project-status status-${projectQuery.data?.status ?? "created"}`}>{projectQuery.data?.status ?? "loading"}</span></div></div>
    {!videoId && <div className="studio-notice"><FileVideo2 size={20} /><div><strong>No video in this project yet</strong><p>Upload a video from your dashboard to start analyzing and editing.</p></div><Link className="button button-outline" to="/app">Go to dashboard <ArrowRight size={14} /></Link></div>}
    {videoId && <div className="studio-grid">
      <div className="studio-main-column">
        <div className="preview-card">
          <div className="preview-topline"><span><span className="live-dot" /> {previewMode === "rendered" ? "RENDERED OUTPUT" : "SOURCE FOOTAGE"}</span><div className="preview-toolbar">{renderPreviewQuery.data?.url && <div className="preview-switch" role="group" aria-label="Video preview"><button type="button" aria-pressed={previewMode === "source"} onClick={() => setPreviewMode("source")}>Original</button><button type="button" aria-pressed={previewMode === "rendered"} onClick={() => setPreviewMode("rendered")}>Edited</button></div>}<span>{busy ? `PROCESSING · ${job?.progress ?? 0}%` : job?.status === "completed" ? "ANALYSIS COMPLETE" : "VIDEO PREVIEW"}</span></div></div>
          <div id="video-preview" className="video-preview">{previewUrl ? <video key={previewUrl} className="source-video" src={previewUrl} controls preload="metadata" /> : <div className="video-load-state">{videoQuery.isLoading || renderPreviewQuery.isLoading ? <LoaderCircle className="spin" size={26} /> : <FileVideo2 size={26} />}<span>{previewMode === "rendered" ? renderPreviewQuery.isError ? "Rendered preview could not be loaded." : "Loading rendered video..." : videoQuery.isError ? "Video preview could not be loaded." : "Loading source video..."}</span></div>}</div>
          {job && <div className="job-progress"><div className="job-progress-label"><span>{job.current_stage || job.status}</span><span>{job.progress}%</span></div><div className="progress-track"><i style={{ width: `${job.progress}%` }} /></div>{job.status === "failed" && <div className="form-error">{job.error_message ?? "Processing failed."}</div>}</div>}
          <div className="timeline"><div className="timeline-ruler"><span>00:00</span><span>{formatTime(duration / 4)}</span><span>{formatTime(duration / 2)}</span><span>{formatTime(duration * 3 / 4)}</span><span>{formatTime(duration)}</span></div><div className="timeline-track"><span className="track-label">SCENES</span><div className="timeline-bars">{timelineScenes.map((scene, index) => <i key={`${scene.start}-${index}`} title={`${formatTime(scene.start)} – ${formatTime(scene.end)}`} style={{ left: `${duration ? scene.start / duration * 100 : 0}%`, width: `${duration ? Math.max((scene.end - scene.start) / duration * 100, 0.6) : 100}%` }} />)}</div></div><div className="timeline-track audio-track"><span className="track-label">CAPTIONS</span><div className="caption-track">{analysisQuery.data?.transcript_segments.slice(0, 60).map((segment, index) => <i key={`${segment.start}-${index}`} title={segment.text} style={{ left: `${duration ? segment.start / duration * 100 : 0}%`, width: `${duration ? Math.max((segment.end - segment.start) / duration * 100, 0.5) : 1}%` }} />)}</div></div><div className="timeline-note">{duration ? `${formatTime(duration)} source · scene changes and Whisper captions` : "Scene and caption tracks appear after analysis"}</div></div>
        </div>
        <div className="analysis-panel"><div className="panel-heading"><div><span className="section-kicker">THE STORY SO FAR</span><h2><Sparkles size={17} /> AI analysis</h2></div><span className={`analysis-pill ${analysisQuery.data ? "done" : ""}`}>{analysisQuery.data ? <><Check size={12} /> ANALYZED</> : busy ? <><LoaderCircle size={12} className="spin" /> WORKING</> : "PENDING"}</span></div>
          {analysisQuery.isLoading || busy ? <div className="analysis-wait"><LoaderCircle size={18} className="spin" /><span>{job?.current_stage ?? "Analysis is running. This can take a few minutes."}</span></div> : analysisQuery.isError ? <div className="analysis-wait muted"><div><span>Analysis is not available yet. Processing may have failed or is still queued.</span><div className="analysis-retry"><button className="quiet-button" onClick={() => retryAnalysis("auto")}><RotateCw size={13} /> Retry analysis</button>{analysisError && <span className="retry-error">{analysisError}</span>}</div></div></div> : analysisQuery.data ? <div className="analysis-content"><p>{analysisQuery.data.video_summary}</p><div className="analysis-score"><div><strong>{analysisQuery.data.engagement_score}</strong><span>/ 100</span></div><p>Heuristic engagement potential<br /><small>Not a prediction of reach or virality</small></p></div><h3>Moments worth a closer look</h3>{analysisQuery.data.best_moments.map((moment, i) => <div className="moment-row" key={`${moment.start}-${i}`}><span>{formatTime(moment.start)} – {formatTime(moment.end)}</span><p>{moment.reason}</p></div>)}{analysisQuery.data.recommendations.map((text, i) => <div className="recommendation-row" key={i}><Sparkles size={13} /> {text}</div>)}<div className="analysis-retry"><button className="quiet-button" onClick={() => retryAnalysis("hi")}><RotateCw size={13} /> Reanalyze as Hindi</button>{analysisError && <span className="retry-error">{analysisError}</span>}<small>Hindi speech stays Hindi; other speech is translated to English.</small></div></div> : <div className="analysis-wait muted">Upload a video to generate transcription and scene-aware recommendations.</div>}
        </div>
      </div>
      <aside className="studio-controls"><div className="controls-heading"><div className="control-icon"><WandSparkles size={17} /></div><div><span className="section-kicker">MAKE IT YOURS</span><h2>Editing controls</h2></div></div>
        <div className="control-label">EDITING STYLE<div className="style-options" role="group" aria-label="Editing style">{STYLES.map((option) => <button key={option} type="button" aria-pressed={style === option} className={`style-option ${style === option ? "selected" : ""}`} onClick={() => setStyle(option)}>{option}</button>)}</div></div>
        <div className="control-label">ASPECT RATIO<div className="ratio-options" role="group" aria-label="Aspect ratio">{RATIOS.map((option) => <button key={option} type="button" aria-pressed={ratio === option} className={`ratio-option ${ratio === option ? "selected" : ""}`} onClick={() => setRatio(option)}><span className={`ratio-shape ratio-${option.replace(":", "-")}`} />{option}</button>)}</div></div>
        <div className="selected-settings" aria-live="polite">Next export: {style} · {ratio}</div>
        <div className="render-note"><Film size={15} /><span>Rendering uses FFmpeg on the original video. Captions are included when analysis is complete.</span></div>
        {renderError && <div className="form-error">{renderError}</div>}
        {renderJob && <div className="render-status"><span>{renderQuery.data?.status === "completed" ? "Render complete" : renderQuery.data?.current_stage ?? "Render queued"}</span><div className="progress-track"><i style={{ width: `${renderQuery.data?.progress ?? 0}%` }} /></div>{renderQuery.data?.error_message && <small>{renderQuery.data.error_message}</small>}</div>}
        <button className="button button-primary render-button" disabled={!videoId || videoQuery.isLoading || renderBusy} onClick={exportVideo}>{renderQuery.data?.status === "completed" ? <><RotateCw size={15} /> Render another version</> : renderBusy ? <><LoaderCircle size={15} className="spin" /> Rendering...</> : videoQuery.isLoading ? <><LoaderCircle size={15} className="spin" /> Loading video...</> : <><WandSparkles size={15} /> Render this edit <ArrowRight size={15} /></>}</button>
        {renderQuery.data?.status === "completed" && <button className="button button-outline preview-button" type="button" disabled={!renderPreviewQuery.data?.url} onClick={() => { setPreviewMode("rendered"); document.getElementById("video-preview")?.scrollIntoView({ behavior: "smooth", block: "center" }); }}>{renderPreviewQuery.isLoading ? <><LoaderCircle size={15} className="spin" /> Preparing preview...</> : <><Eye size={15} /> Preview finished video</>}</button>}
        <button className="button button-outline download-button" disabled={!renderJob || renderQuery.data?.status !== "completed"} onClick={downloadVideo}><Download size={15} /> Download finished video</button>
        <div className="controls-footnote">AI editing suggestions are heuristic. Review the rendered result before publishing.</div>
      </aside>
    </div>}
  </div>;
}
