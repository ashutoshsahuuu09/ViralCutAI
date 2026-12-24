import { ChangeEvent, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, ArrowUpRight, Clock3, FileVideo2, Film, LoaderCircle, Plus, Search, Sparkles, Trash2, Upload, Video } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../services/api";
import { useAuth } from "../stores/auth";

function prettyDate(value: string) {
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(new Date(value));
}

export default function Dashboard() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");
  const projectsQuery = useQuery({ queryKey: ["projects"], queryFn: api.projects });
  const createMutation = useMutation({ mutationFn: api.createProject });
  const deleteMutation = useMutation({
    mutationFn: api.deleteProject,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["projects"] }),
  });
  const projects = projectsQuery.data ?? [];
  const recent = projects.slice(0, 3);

  function deleteProject(projectId: string, title: string) {
    if (!window.confirm(`Remove "${title}" from your projects?`)) return;
    deleteMutation.mutate(projectId);
  }

  async function handleUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setError("");
    if (!["video/mp4", "video/quicktime", "video/webm", "video/x-matroska"].includes(file.type) && !/\.(mp4|mov|webm|mkv)$/i.test(file.name)) {
      setError("Choose an MP4, MOV, WEBM, or MKV video file.");
      return;
    }
    if (file.size > 2 * 1024 * 1024 * 1024) {
      setError("The maximum video size is 2 GB.");
      return;
    }
    setUploading(true);
    setProgress(0);
    try {
      const project = await createMutation.mutateAsync(file.name.replace(/\.[^.]+$/, ""));
      const result = await api.uploadVideo(project.id, file, setProgress);
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      window.location.href = `/studio/${project.id}?video=${result.video_id}&job=${result.job_id}`;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The upload could not be completed.");
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
    } finally { setUploading(false); }
  }

  return <div className="dashboard-page">
    <input ref={inputRef} id="video-upload" type="file" accept="video/mp4,video/quicktime,video/webm,video/x-matroska,.mkv" hidden onChange={handleUpload} />
    <div className="page-heading"><div><div className="section-kicker">YOUR CREATIVE SPACE</div><h1>Good ideas deserve<br /><span>great edits.</span></h1><p>Hey {user?.name?.split(" ")[0] ?? "there"} — what's the story today?</p></div><button className="button button-primary" disabled={uploading} onClick={() => inputRef.current?.click()}>{uploading ? <><LoaderCircle className="spin" size={16} /> Uploading {progress}%</> : <><Plus size={17} /> New video</>}</button></div>
    {uploading && <div className="upload-progress"><div className="progress-caption"><span>Uploading your video...</span><span>{progress}%</span></div><div className="progress-track"><i style={{ width: `${progress}%` }} /></div><small>Keep this page open while the upload completes.</small></div>}
    {error && <div className="form-error dashboard-error" role="alert">{error}</div>}
    <div className="dashboard-stats"><div className="stat-card"><div className="stat-label"><span>PROJECTS</span><Film size={16} /></div><strong>{projects.length.toString().padStart(2, "0")}</strong><small>Stories in your workspace</small></div><div className="stat-card"><div className="stat-label"><span>VIDEO MINUTES</span><Clock3 size={16} /></div><strong>—</strong><small>Usage tracking is coming soon</small></div><div className="stat-card stat-card-purple"><div className="stat-label"><span>READY WHEN YOU ARE</span><Sparkles size={16} /></div><strong>Make it<br />a good one.</strong><small>AI suggests. You direct.</small></div></div>
    <section className="projects-section" id="projects"><div className="section-heading"><div><span className="section-kicker">THE WORK IN PROGRESS</span><h2>Your projects <span className="count-pill">{projects.length}</span></h2></div><button className="quiet-button" onClick={() => inputRef.current?.click()}>Upload a video <ArrowRight size={14} /></button></div>
      {deleteMutation.isError && <div className="form-error dashboard-error" role="alert">{deleteMutation.error instanceof Error ? deleteMutation.error.message : "Project could not be deleted."}</div>}
      {projectsQuery.isLoading ? <div className="loading-state"><LoaderCircle className="spin" size={22} /> Loading your projects...</div> : projectsQuery.isError ? <div className="empty-state"><FileVideo2 size={26} /><h3>Couldn't load your workspace</h3><p>{projectsQuery.error instanceof Error ? projectsQuery.error.message : "Check the backend connection and try again."}</p><button className="button button-outline" onClick={() => projectsQuery.refetch()}>Try again</button></div> : projects.length === 0 ? <div className="empty-state"><div className="empty-icon"><Video size={24} /></div><h3>Your next story starts here.</h3><p>Upload footage to create your first project. Your original stays safe while you shape the edit.</p><button className="button button-outline" onClick={() => inputRef.current?.click()}><Upload size={15} /> Choose a video</button><small>MP4, MOV, WEBM or MKV · max 2 GB</small></div> : <div className="project-grid">{recent.map((project, index) => <article className="project-card" key={project.id}><Link className="project-card-link" to={`/studio/${project.id}`}><div className={`project-thumb thumb-${index % 3}`}><span className="thumb-mark"><Video size={19} /></span><span className={`project-status status-${project.status}`}>{project.status.replace("_", " ")}</span><span className="project-open"><ArrowUpRight size={15} /></span></div><div className="project-meta"><div><strong>{project.title}</strong><small>{prettyDate(project.updated_at)}</small></div><span className="project-type"><FileVideo2 size={14} /></span></div></Link><button className="project-delete" type="button" aria-label={`Delete ${project.title}`} title={`Delete ${project.title}`} disabled={deleteMutation.isPending} onClick={() => deleteProject(project.id, project.title)}><Trash2 size={14} /></button></article>)}</div>}
      {projects.length > 3 && <span className="quiet-button all-projects"><Search size={14} /> Showing your latest 3 projects</span>}
    </section>
    <section className="dashboard-bottom"><div><div className="small-ornament"><Sparkles size={15} /></div><div><strong>Great editing starts with a clear point of view.</strong><p>Upload your footage and we'll help you find the moments that matter.</p></div><button className="quiet-button" onClick={() => inputRef.current?.click()}>Start with a video <ArrowRight size={14} /></button></div></section>
  </div>;
}
