import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import {
  Activity, ArrowDown, ArrowRight, ArrowUp, AudioLines, BadgeCheck, BookOpen, Captions,
  Check, ChevronDown, CircleHelp, Clock3, Clapperboard, Download, ExternalLink,
  FileText, Film, FolderKanban, FolderOpen, Library, LoaderCircle, MoreHorizontal, Music2, PanelsTopLeft,
  Pencil, Play, Plus, RefreshCw, Search, ShieldCheck, Sparkles, Upload, WandSparkles, X,
} from "lucide-react";
import { api, downloadPost, jsonBody, readableError } from "./api";

type Toast = { kind: "success" | "error" | "info"; text: string };
type Project = { slug: string; name: string; status?: string; production_status?: string; current_stage?: string; output_count?: number; latest_output?: string; modified_at?: string; workflow_status?: any; error?: string };
type Job = { job_id: string; project_slug: string; kind: string; status: string; progress?: number; message?: string; error?: string; updated_at: string; result?: any };
type LoadedResource<T> = { url: string; value: T };
type FailedResource = { url: string; message: string };
type PageProps = {
  section: string; slug: string; project: any; projects: Project[]; jobs: Job[]; refreshKey: number;
  busy: boolean; navigate: (path: string) => void; refresh: () => void;
  run: <T>(operation: () => Promise<T>, success?: string) => Promise<T | undefined>;
  watchJob: (job: Job) => void; setToast: (toast: Toast | null) => void;
};
type Resource<T> = { data: T | null; loading: boolean; error: string | null; reload: () => void };
type ScriptBuffer = { title: string; topic: string; narration_text: string; language: string; audience: string; tone: string; hook: string; updated_at?: string | null };

function useResource<T>(url: string | null, refreshKey: number): Resource<T> {
  const [loaded, setLoaded] = useState<LoadedResource<T> | null>(null);
  const [loading, setLoading] = useState(false);
  const [failure, setFailure] = useState<FailedResource | null>(null);
  const [localVersion, setLocalVersion] = useState(0);
  useEffect(() => {
    if (!url) return;
    let current = true;
    setLoading(true);
    api<T>(url).then((value) => { if (current) { setLoaded({ url, value }); setFailure(null); } })
      .catch((reason) => { if (current) setFailure({ url, message: readableError(reason) }); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [url, refreshKey, localVersion]);
  return {
    data: loaded?.url === url ? loaded.value : null,
    loading: loading && loaded?.url !== url,
    error: failure?.url === url ? failure.message : null,
    reload: () => setLocalVersion((value) => value + 1),
  };
}

function SectionTitle({ eyebrow, title, description, actions }: { eyebrow?: string; title: string; description?: string; actions?: ReactNode }) {
  return <div className="section-title-row"><div>{eyebrow && <div className="eyebrow">{eyebrow}</div>}<h1>{title}</h1>{description && <p>{description}</p>}</div>{actions && <div className="section-title-actions">{actions}</div>}</div>;
}

function Panel({ title, subtitle, actions, children, className = "" }: { title?: string; subtitle?: string; actions?: ReactNode; children: ReactNode; className?: string }) {
  return <section className={`panel ${className}`}><div className="panel-head">{(title || subtitle) && <div>{title && <h2>{title}</h2>}{subtitle && <p>{subtitle}</p>}</div>}{actions && <div className="panel-actions">{actions}</div>}</div>{children}</section>;
}

function Button({ children, variant = "secondary", icon, disabled, onClick, type = "button", title }: { children: ReactNode; variant?: "primary" | "secondary" | "quiet" | "danger"; icon?: ReactNode; disabled?: boolean; onClick?: () => void; type?: "button" | "submit"; title?: string }) {
  return <button type={type} title={title} disabled={disabled} onClick={onClick} className={`button ${variant}`}>{icon}{children}</button>;
}

function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: "green" | "blue" | "amber" | "red" | "neutral" }) {
  return <span className={`badge ${tone}`}><span className="badge-dot" />{children}</span>;
}

function EmptyState({ icon, title, detail, action }: { icon?: ReactNode; title: string; detail: string; action?: ReactNode }) {
  return <div className="empty-state"><div className="empty-icon">{icon || <FolderOpen size={20} />}</div><h3>{title}</h3><p>{detail}</p>{action && <div>{action}</div>}</div>;
}

function Loading({ label = "Loading workspace" }: { label?: string }) {
  return <div className="loading-row"><LoaderCircle size={16} className="spin" />{label}</div>;
}

function TextInput({ label, value, onChange, placeholder, type = "text", help }: { label: string; value: string | number; onChange: (value: string) => void; placeholder?: string; type?: string; help?: string }) {
  return <label className="field"><span>{label}</span><input type={type} value={value} placeholder={placeholder} onChange={(event) => onChange(event.target.value)} />{help && <small>{help}</small>}</label>;
}

function SelectInput({ label, value, onChange, options }: { label: string; value: string; onChange: (value: string) => void; options: Array<[string, string]> }) {
  return <label className="field"><span>{label}</span><div className="select-wrap"><select value={value} onChange={(event) => onChange(event.target.value)}>{options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}</select><ChevronDown size={14} /></div></label>;
}

function FilePicker({ accept, multiple, onFiles, label = "Choose file" }: { accept: string; multiple?: boolean; onFiles: (files: FileList) => void; label?: string }) {
  return <label className="button secondary file-picker"><Upload size={15} />{label}<input type="file" accept={accept} multiple={multiple} onChange={(event) => event.target.files?.length && onFiles(event.target.files)} /></label>;
}

function formatDate(value?: string) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

function formatDuration(seconds?: number) {
  if (!seconds || !Number.isFinite(seconds)) return "—";
  const whole = Math.round(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

function toneFor(status?: string): "green" | "blue" | "amber" | "red" | "neutral" {
  if (["complete", "approved", "valid", "ready"].includes(status || "")) return "green";
  if (["running", "rendering", "reviewing", "downloaded"].includes(status || "")) return "blue";
  if (["blocked", "failed", "rejected", "invalid"].includes(status || "")) return "red";
  if (["pending", "queued", "unreviewed", "planned"].includes(status || "")) return "amber";
  return "neutral";
}

export function PageRouter(props: PageProps) {
  const { section, slug } = props;
  if (section === "dashboard" && !slug) return <DashboardPage {...props} />;
  if (section === "projects" && !slug) return <ProjectsPage {...props} />;
  if (section === "jobs" && !slug) return <JobsPage {...props} />;
  if (section === "settings" && !slug) return <GlobalSettingsPage {...props} />;
  if (!slug) return <ProjectRequired {...props} />;
  switch (section) {
    case "overview": return <ProjectOverview {...props} />;
    case "research": return <ResearchPage {...props} />;
    case "script": return <ScriptPage {...props} />;
    case "voice": return <VoicePage {...props} />;
    case "scenes": return <ScenesPage {...props} />;
    case "references": return <ReferencesPage {...props} />;
    case "flow": return <FlowPage {...props} />;
    case "media": return <MediaPage {...props} />;
    case "assets": return <AssetManagerPage {...props} />;
    case "review": return <ReviewPage {...props} />;
    case "captions": return <CaptionsPage {...props} />;
    case "timeline": return <TimelinePage {...props} />;
    case "audio": return <VoicePage {...props} audioMode />;
    case "effects": return <EffectsPage {...props} />;
    case "render": return <RenderPage {...props} />;
    case "export": return <ExportPage {...props} />;
    case "templates": return <TemplatesPage {...props} />;
    case "jobs": return <JobsPage {...props} />;
    case "settings": return <ProjectSettingsPage {...props} />;
    default: return <ProjectOverview {...props} />;
  }
}

function ProjectRequired({ projects, navigate }: PageProps) {
  return <div className="content-wrap"><SectionTitle eyebrow="Workspace" title="Choose a project" description="Production tools are scoped to one project so assets and jobs remain isolated." /><div className="project-picker-grid">{projects.slice(0, 8).map((item) => <button key={item.slug} className="project-pick-card" onClick={() => navigate(`${item.slug}/overview`)}><div className="project-card-icon"><Film size={19} /></div><div><b>{item.name}</b><span>{item.slug}</span></div><ArrowRight size={16} /></button>)}</div></div>;
}

function DashboardPage({ projects, jobs, navigate }: PageProps) {
  const active = projects.filter((item) => item.status !== "archived");
  const recent = [...jobs].slice(0, 4);
  return <div className="content-wrap dashboard-page">
    <SectionTitle eyebrow="Tuesday, November 10" title="Good to see you" description="Pick up where you left off or start a new production." actions={<Button variant="primary" icon={<Plus size={16} />} onClick={() => navigate("projects?new=1")}>New project</Button>} />
    <div className="metric-grid">
      <div className="metric-card"><div className="metric-label">Active projects</div><div className="metric-value">{active.length}</div><div className="metric-note"><FolderKanban size={14} /> In this workspace</div></div>
      <div className="metric-card"><div className="metric-label">Jobs in progress</div><div className="metric-value">{jobs.filter((item) => ["running", "queued"].includes(item.status)).length}</div><div className="metric-note"><Activity size={14} /> Background operations</div></div>
      <div className="metric-card"><div className="metric-label">Ready to export</div><div className="metric-value">{active.filter((item) => (item.output_count || 0) > 0).length}</div><div className="metric-note"><BadgeCheck size={14} /> Existing video outputs</div></div>
    </div>
    <div className="dashboard-columns">
      <Panel title="Recent projects" subtitle="Your latest production work" actions={<Button variant="quiet" onClick={() => navigate("projects")}>View all <ArrowRight size={14} /></Button>}>
        {active.length ? <div className="project-list">{active.slice(0, 5).map((item) => <ProjectRow key={item.slug} project={item} navigate={navigate} />)}</div> : <EmptyState title="No projects yet" detail="Create a project to begin working with scripts, media and renders." action={<Button variant="primary" icon={<Plus size={15} />} onClick={() => navigate("projects?new=1")}>Create project</Button>} />}
      </Panel>
      <Panel title="Recent activity" subtitle="Persistent local jobs" actions={<Button variant="quiet" onClick={() => navigate("jobs")}>Open job manager <ArrowRight size={14} /></Button>}>
        {recent.length ? <div className="activity-list">{recent.map((job) => <div className="activity-row" key={job.job_id}><div className={`activity-icon ${toneFor(job.status)}`}><Activity size={15} /></div><div className="activity-copy"><b>{job.kind.replaceAll(".", " ")}</b><span>{job.project_slug} · {job.message}</span></div><Badge tone={toneFor(job.status)}>{job.status}</Badge></div>)}</div> : <EmptyState icon={<Clock3 size={20} />} title="Nothing running" detail="Voice, caption and render jobs appear here and survive a browser refresh." />}
      </Panel>
    </div>
    <Panel title="Production stages" subtitle="A clear path from idea to export"><div className="stage-strip">{[{ n: "01", label: "Plan", icon: BookOpen }, { n: "02", label: "Write", icon: FileText }, { n: "03", label: "Produce", icon: AudioLines }, { n: "04", label: "Edit", icon: Film }, { n: "05", label: "Export", icon: Download }].map(({ n, label, icon: Icon }, i) => <button key={n} onClick={() => navigate(["research", "script", "voice", "timeline", "render"][i])} className="stage-step"><span className="stage-number">{n}</span><span className="stage-icon"><Icon size={18} /></span><b>{label}</b><ArrowRight size={14} className="stage-arrow" /></button>)}</div></Panel>
  </div>;
}

function ProjectRow({ project, navigate }: { project: Project; navigate: (path: string) => void }) {
  const stage = project.current_stage || "planning";
  const rendered = (project.output_count || 0) > 0;
  return <button className="project-row" onClick={() => navigate(`${project.slug}/overview`)}><div className="project-card-icon"><Film size={18} /></div><div className="project-row-name"><b>{project.name}</b><span>{project.slug}</span></div><div className="project-row-stage"><Badge tone={rendered ? "green" : toneFor(stage)}>{rendered ? "has output" : stage.replaceAll("_", " ")}</Badge></div><div className="project-row-date">{formatDate(project.modified_at)}</div><ArrowRight size={15} /></button>;
}

function ProjectsPage(props: PageProps) {
  const { projects, navigate, run, refresh, setToast } = props;
  const [query, setQuery] = useState("");
  const [showCreate, setShowCreate] = useState(() => window.location.hash.includes("new=1"));
  const [uploading, setUploading] = useState(false);
  const rows = projects.filter((item) => `${item.name} ${item.slug}`.toLowerCase().includes(query.toLowerCase()));
  const createProject = async (name: string, slug: string, topic: string) => {
    const created = await run(async () => {
      const result = await api<{ slug: string }>("/projects", jsonBody({ name, slug, template: "vertical_explainer" }));
      await api(`/projects/${slug}/scripts/editor-buffer`, { method: "PUT", body: JSON.stringify({ title: name, topic: topic || name, narration_text: "", language: "en", audience: "general audience", tone: "clear", hook: "" }) });
      return result;
    }, "Project created");
    if (created) { setShowCreate(false); navigate(`${created.slug}/research`); }
  };
  const importZip = async (file: File) => {
    const body = new FormData(); body.append("archive", file); setUploading(true);
    await run(() => api("/projects/import", { method: "POST", body }), "Project imported");
    setUploading(false); refresh();
  };
  return <div className="content-wrap"><SectionTitle eyebrow="Library" title="Projects" description={`${projects.length} projects in this local workspace`} actions={<><FilePicker accept=".zip" label="Import archive" onFiles={(files) => void importZip(files[0])} /><Button variant="primary" icon={<Plus size={16} />} onClick={() => setShowCreate(true)}>New project</Button></>} />
    <Panel className="projects-panel" title="All projects" subtitle="Search, open, duplicate or archive a project" actions={<div className="inline-search"><Search size={15} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by name or slug" /></div>}>
      {rows.length ? <div className="project-table"><div className="table-header"><span>Project</span><span>Stage</span><span>Status</span><span>Modified</span><span /></div>{rows.map((item) => <div className="project-table-row" key={item.slug}><button className="table-project-name" onClick={() => navigate(`${item.slug}/overview`)}><span className="project-card-icon"><Film size={17} /></span><span><b>{item.name}</b><small>{item.slug}</small></span></button><span className="table-stage">{item.current_stage || "Planning"}</span><Badge tone={item.status === "archived" ? "neutral" : item.production_status && item.production_status !== "in_progress" ? "green" : "blue"}>{item.status === "archived" ? "archived" : item.production_status === "complete" ? "complete" : item.production_status === "rendered" ? "rendered · QA open" : item.status || "draft"}</Badge><span className="table-date">{formatDate(item.modified_at)}</span><ProjectRowActions project={item} refresh={refresh} setToast={setToast} /></div>)}</div> : <EmptyState icon={<Search size={18} />} title="No matches" detail="Try a different project name or create a new workspace." />}
    </Panel>
    {uploading && <div className="inline-callout"><LoaderCircle size={15} className="spin" />Importing and validating project archive…</div>}
    {showCreate && <CreateProjectModal onClose={() => setShowCreate(false)} onCreate={createProject} />}
  </div>;
}

function ProjectRowActions({ project, refresh, setToast }: { project: Project; refresh: () => void; setToast: (toast: Toast | null) => void }) {
  const [open, setOpen] = useState(false);
  const rename = async () => {
    const name = window.prompt("Project name", project.name);
    if (!name?.trim()) return;
    try { await api(`/projects/${project.slug}`, { method: "PATCH", body: JSON.stringify({ slug: project.slug, name: name.trim() }) }); refresh(); setToast({ kind: "success", text: "Project renamed" }); }
    catch (error) { setToast({ kind: "error", text: readableError(error) }); }
  };
  const archive = async () => {
    if (!window.confirm(`Archive “${project.name}”? The files remain in the workspace.`)) return;
    try { await api(`/projects/${project.slug}/archive`, { method: "POST" }); refresh(); setToast({ kind: "success", text: "Project archived" }); }
    catch (error) { setToast({ kind: "error", text: readableError(error) }); }
  };
  return <div className="row-menu"><button className="icon-button" title="Project actions" onClick={() => setOpen((value) => !value)}><MoreHorizontal size={17} /></button>{open && <div className="menu-popover"><button onClick={rename}><Pencil size={14} />Rename</button><button onClick={() => void downloadPost(`/api/projects/${project.slug}/backup`, `${project.slug}.zip`).catch((error) => setToast({ kind: "error", text: readableError(error) }))}><Download size={14} />Backup project</button><button className="danger-text" onClick={() => void archive()}><X size={14} />Archive</button></div>}</div>;
}

function CreateProjectModal({ onClose, onCreate }: { onClose: () => void; onCreate: (name: string, slug: string, topic: string) => void }) {
  const [name, setName] = useState(""); const [slug, setSlug] = useState(""); const [topic, setTopic] = useState("");
  const slugify = (value: string) => value.toLowerCase().replace(/[^a-z0-9_-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 70);
  const updateName = (value: string) => { setName(value); setSlug(slugify(value)); if (!topic) setTopic(value); };
  return <div className="modal-backdrop" onClick={onClose}><form className="modal-card" onSubmit={(event) => { event.preventDefault(); onCreate(name.trim(), slug, topic.trim()); }} onClick={(event) => event.stopPropagation()}><div className="modal-head"><div><div className="eyebrow">New production</div><h2>Start with an idea</h2></div><button className="icon-button" type="button" onClick={onClose}><X size={17} /></button></div><p className="modal-description">Create a clean project workspace. Your idea is saved to Script Studio as the starting topic.</p><TextInput label="Project name" value={name} onChange={updateName} placeholder="How does GPS work?" /><TextInput label="Workspace slug" value={slug} onChange={(value) => setSlug(slugify(value))} help="Used in the project folder name." /><label className="field"><span>Idea or topic</span><textarea value={topic} onChange={(event) => setTopic(event.target.value)} placeholder="What should this video explain?" rows={3} /></label><div className="modal-actions"><Button onClick={onClose}>Cancel</Button><Button variant="primary" type="submit" disabled={!name.trim() || !slug.trim()} icon={<Plus size={15} />}>Create project</Button></div></form></div>;
}

function ProjectOverview({ slug, project, navigate, refresh, run, setToast }: PageProps) {
  const history = useResource<any[]>(slug ? `/projects/${slug}/history` : null, 0);
  const detail = project;
  if (!detail) return <div className="content-wrap"><Loading /></div>;
  const stages = detail.workflow?.stages || [];
  const validatedOutput = detail.outputs?.find((output: any) => output.validation?.valid);
  const duplicate = async () => {
    const proposed = `${slug}-copy`;
    const nextSlug = window.prompt("New workspace slug", proposed);
    if (!nextSlug) return;
    const created = await run(() => api(`/projects/${slug}/duplicate`, jsonBody({ slug: nextSlug, name: `${detail.manifest.name} copy`, include_original_script: true })), "Project setup duplicated");
    if (created) refresh();
  };
  const rename = async () => {
    const name = window.prompt("Project name", detail.manifest.name);
    if (!name?.trim()) return;
    await run(() => api(`/projects/${slug}`, { method: "PATCH", body: JSON.stringify({ slug, name: name.trim() }) }), "Project renamed");
  };
  const archive = async () => {
    if (!window.confirm(`Archive “${detail.manifest.name}”? Project files stay in the workspace.`)) return;
    await run(() => api(`/projects/${slug}/archive`, { method: "POST" }), "Project archived");
  };
  return <div className="content-wrap">
    <div className="project-hero"><div className="project-hero-left"><div className="project-hero-icon"><Film size={23} /></div><div><div className="eyebrow">Project workspace <span className="dot-sep">·</span> {slug} {detail.production_status === "rendered" && <Badge tone="green">Rendered · QA open</Badge>}{detail.production_status === "complete" && <Badge tone="green">Complete</Badge>}</div><h1>{detail.manifest.name}</h1><p>{detail.manifest.language?.toUpperCase()} <span>·</span> {detail.manifest.aspect_ratio} <span>·</span> {detail.manifest.resolution?.width} × {detail.manifest.resolution?.height} <span>·</span> {detail.manifest.fps} FPS</p></div></div><div className="project-hero-actions"><Button onClick={() => void rename()} icon={<Pencil size={15} />}>Rename</Button><Button onClick={() => void duplicate()}>Duplicate setup</Button><Button onClick={() => void downloadPost(`/api/projects/${slug}/backup`, `${slug}.zip`).catch((error) => setToast({ kind: "error", text: readableError(error) }))} icon={<Download size={15} />}>Backup</Button><Button variant="danger" onClick={() => void archive()}>Archive</Button><Button variant="primary" onClick={() => navigate(`${slug}/render`)} icon={<Clapperboard size={15} />}>Open render</Button></div></div>
    <div className="metric-grid four"><div className="metric-card"><div className="metric-label">Assets registered</div><div className="metric-value">{detail.asset_count}</div><div className="metric-note"><Library size={14} /> {detail.approved_asset_count} approved</div></div><div className="metric-card"><div className="metric-label">Scene plan</div><div className="metric-value">{detail.scene_count}</div><div className="metric-note"><PanelsTopLeft size={14} /> shots</div></div><div className="metric-card"><div className="metric-label">Narration versions</div><div className="metric-value">{detail.audio_count}</div><div className="metric-note"><AudioLines size={14} /> verified artifacts</div></div><div className="metric-card"><div className="metric-label">Video outputs</div><div className="metric-value">{detail.outputs?.length || 0}</div><div className="metric-note"><Film size={14} /> {validatedOutput ? "technical profile verified" : "no validated output"}</div></div></div>
    {validatedOutput && <div className="output-spotlight"><div className="output-copy"><Badge tone="green">Existing output validated</Badge><h2>{validatedOutput.filename}</h2><p>{formatDuration(validatedOutput.validation.duration_seconds)} <span>·</span> {validatedOutput.validation.video.width} × {validatedOutput.validation.video.height} <span>·</span> H.264 / AAC</p><Button variant="primary" icon={<Play size={15} />} onClick={() => navigate(`${slug}/export`)}>Preview and download</Button></div><video src={`/api/projects/${slug}/outputs/${encodeURIComponent(validatedOutput.filename)}`} controls preload="metadata" /></div>}
    <div className="overview-columns"><Panel title="Production progress" subtitle="Derived from project artifacts"><div className="stage-list">{stages.map((stage: any, index: number) => <button key={stage.stage_id} className="stage-list-row" onClick={() => navigate(`${slug}/${stage.stage_id === "narration" ? "script" : stage.stage_id === "voiceover" ? "voice" : stage.stage_id === "scene_plan" ? "scenes" : stage.stage_id === "clips" ? "flow" : stage.stage_id === "render" ? "render" : stage.stage_id === "validation" ? "export" : stage.stage_id === "research" ? "research" : "overview"}`)}><span className={`stage-check ${stage.status}`}>{stage.status === "complete" ? <Check size={13} /> : String(index + 1).padStart(2, "0")}</span><span className="stage-list-name"><b>{stage.stage_id.replaceAll("_", " ")}</b><small>{stage.detail || stage.outputs?.join(", ") || "Not started"}</small></span><Badge tone={toneFor(stage.status)}>{stage.status}</Badge><ArrowRight size={14} /></button>)}</div></Panel>
      <Panel title="Project history" subtitle={`${history.data?.length || 0} recorded artifacts`} actions={<Button variant="quiet" onClick={() => history.reload()} icon={<RefreshCw size={14} />}>Refresh</Button>}>{history.loading ? <Loading /> : history.data?.length ? <div className="history-list">{history.data.slice(0, 7).map((event, index) => <div className="history-row" key={`${event.path}-${index}`}><div className="history-dot" /><div><b>{event.name}</b><span>{event.path}</span></div><time>{formatDate(event.modified_at)}</time></div>)}</div> : <EmptyState title="No artifact history" detail="Versioned scripts, prompts, captions, renders and reports will be listed here." />}</Panel></div>
    <div className="subtle-callout"><ShieldCheck size={16} />Opening this project reads its existing artifacts. Approved scripts, registered assets, review history and renders remain in their current paths.</div>
  </div>;
}

function ResearchPage({ slug, refreshKey, run }: PageProps) {
  const resource = useResource<any>(`/projects/${slug}/research`, refreshKey);
  const [notes, setNotes] = useState("");
  const [sourceTitle, setSourceTitle] = useState(""); const [sourcePublisher, setSourcePublisher] = useState("");
  const [sourceUrl, setSourceUrl] = useState(""); const [sourceFindings, setSourceFindings] = useState("");
  useEffect(() => { if (resource.data) setNotes(resource.data.notes || ""); }, [resource.data]);
  const upload = async (file: File) => {
    const body = new FormData(); body.append("file", file);
    await run(() => api(`/projects/${slug}/research/files`, { method: "POST", body }), "Source file added to project"); resource.reload();
  };
  const saveNotes = async () => {
    const result = await run(() => api(`/projects/${slug}/research/notes`, { method: "PUT", body: JSON.stringify({ content: notes }) }), "Research notes saved as a new version");
    if (result) resource.reload();
  };
  const addSource = async () => {
    const result = await run(() => api(`/projects/${slug}/research/sources`, jsonBody({
      title: sourceTitle, publisher: sourcePublisher, url: sourceUrl,
      source_type: "web", relevant_findings: sourceFindings.split("\n").map((item) => item.trim()).filter(Boolean),
    })), "Source reference added to this project");
    if (result) { setSourceTitle(""); setSourcePublisher(""); setSourceUrl(""); setSourceFindings(""); resource.reload(); }
  };
  const data = resource.data;
  return <div className="content-wrap"><SectionTitle eyebrow="Discovery" title="Research Studio" description="Collect source material and keep verified claims separate from generated narration." actions={<FilePicker accept=".pdf,.docx,.txt,.md,.csv,.json,.html,.rtf" onFiles={(files) => void upload(files[0])} label="Add source file" />} />
    <div className="discovery-banner"><div className="discovery-icon"><Search size={19} /></div><div><b>Start from a topic, link, document or existing script.</b><span>Research packages are imported from source-grounded work. This app does not invent citations or fetch facts without a configured research provider.</span></div><Badge tone={data?.status === "complete" ? "green" : "neutral"}>{data?.status || "loading"}</Badge></div>
    <div className="two-col"><Panel title="Research brief" subtitle="Current validated package">{resource.loading ? <Loading /> : data?.package ? <div className="research-brief"><div className="detail-pair"><span>Topic</span><b>{data.package.topic}</b></div><div className="detail-pair"><span>Audience</span><b>{data.package.target_audience || "Not specified"}</b></div><div className="detail-pair"><span>Language</span><b>{data.package.language || "en"}</b></div><div className="detail-pair"><span>Claims</span><b>{data.package.claims?.length || 0}</b></div><div className="claim-list">{(data.package.claims || []).slice(0, 10).map((claim: any, index: number) => <div className="claim-row" key={claim.claim_id || index}><Badge tone={toneFor(claim.status)}>{claim.status}</Badge><span>{claim.statement}</span></div>)}</div></div> : <EmptyState title="No normalized research package" detail="You can add source files and notes here. Import a validated research package when one is ready." />}</Panel>
      <Panel title="Source library" subtitle="Original files and citation references saved inside this project"><div className="source-add-form"><div className="eyebrow">Add a citation</div><div className="form-row"><TextInput label="Source title" value={sourceTitle} onChange={setSourceTitle} placeholder="Paper or page title" /><TextInput label="Publisher" value={sourcePublisher} onChange={setSourcePublisher} placeholder="Journal or organization" /></div><TextInput label="URL" type="url" value={sourceUrl} onChange={setSourceUrl} placeholder="https://…" /><label className="field"><span>Relevant findings</span><textarea rows={2} value={sourceFindings} onChange={(event) => setSourceFindings(event.target.value)} placeholder="One finding per line. Keep notes faithful to the source." /></label><Button onClick={() => void addSource()} disabled={!sourceTitle.trim() || !sourcePublisher.trim() || !/^https?:\/\//i.test(sourceUrl.trim())} icon={<Plus size={14} />}>Add source reference</Button></div>
        {data?.source_files?.length ? <div className="source-list">{data.source_files.map((item: any) => <div className="source-file-row" key={item.path}><span className="file-icon"><FileText size={16} /></span><div><b>{item.name}</b><span>{(item.size_bytes / 1024 / 1024).toFixed(2)} MB · input/research</span></div><Badge>Original file</Badge></div>)}</div> : <div className="subtle-callout"><FileText size={15} />Upload source documents to preserve the original files alongside citation records.</div>}
        {!!data?.sources?.length && <div className="source-list references-list">{data.sources.map((source: any) => <a key={source.source_id} href={source.url} target="_blank" rel="noreferrer"><ExternalLink size={14} /><span><b>{source.title}</b><small>{source.publisher || source.url}{source.relevant_findings?.length ? ` · ${source.relevant_findings.length} finding notes` : ""}</small></span><Badge>{source.source_id}</Badge></a>)}</div>}
      </Panel></div>
    <Panel title="Research notes" subtitle="Autosave creates a new immutable notes version"><textarea className="notes-editor" value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Add questions, evidence to gather, useful quotations and uncertainty notes…" rows={8} /><div className="panel-foot"><span>Keep your notes tied to sources. Generated claims need their own evidence references.</span><Button variant="primary" onClick={() => void saveNotes()} icon={<Check size={15} />}>Save notes version</Button></div></Panel>
  </div>;
}

function ScriptPage({ slug, refreshKey, refresh, run }: PageProps) {
  const scripts = useResource<any>(`/projects/${slug}/scripts`, refreshKey);
  const research = useResource<any>(`/projects/${slug}/research`, refreshKey);
  const initial = useResource<ScriptBuffer>(`/projects/${slug}/scripts/editor-buffer`, refreshKey);
  const [buffer, setBuffer] = useState<ScriptBuffer | null>(null);
  const [selected, setSelected] = useState<string>("");
  const [claimDrafts, setClaimDrafts] = useState<any[]>([]);
  const [factStatus, setFactStatus] = useState<any>(null);
  const [autosaveState, setAutosaveState] = useState("Saved");
  useEffect(() => { if (initial.data) setBuffer(initial.data); }, [initial.data]);
  useEffect(() => { if (!selected && scripts.data?.versions?.length) setSelected(scripts.data.versions.at(-1).version); }, [scripts.data, selected]);
  useEffect(() => {
    if (!buffer) return;
    setAutosaveState("Saving…");
    const timer = window.setTimeout(() => {
      api(`/projects/${slug}/scripts/editor-buffer`, { method: "PUT", body: JSON.stringify(buffer) })
        .then(() => setAutosaveState("Autosaved"))
        .catch(() => setAutosaveState("Autosave failed"));
    }, 700);
    return () => window.clearTimeout(timer);
  }, [buffer, slug]);
  useEffect(() => {
    if (!selected) { setFactStatus(null); return; }
    let active = true;
    api<any>(`/projects/${slug}/scripts/${selected}/fact-check`).then((value) => {
      if (active) {
        setFactStatus(value);
        setClaimDrafts((value.claims || []).map((claim: any) => ({ ...claim })));
      }
    }).catch(() => { if (active) setFactStatus(null); });
    return () => { active = false; };
  }, [selected, slug, refreshKey]);
  if (!buffer) return <div className="content-wrap"><Loading label="Opening script editor" /></div>;
  const wordCount = buffer.narration_text.trim() ? buffer.narration_text.trim().split(/\s+/).length : 0;
  const duration = Math.max(1, Math.round(wordCount / 150 * 60));
  const update = (key: keyof ScriptBuffer, value: string) => setBuffer((current) => current ? { ...current, [key]: value } : current);
  const saveVersion = async () => { const result = await run(() => api(`/projects/${slug}/scripts/save`, { method: "POST" }), "New script draft version created"); if (result) { refresh(); scripts.reload(); } };
  const saveFactCheck = async () => {
    if (!selected || !claimDrafts.length) return;
    const result = await run(() => api<{ version: string }>(`/projects/${slug}/scripts/${selected}/fact-check/manual`, jsonBody({ claims: claimDrafts })), "Fact-check report saved as a new, hash-bound script version");
    if (result) { setSelected(result.version); scripts.reload(); refresh(); }
  };
  const approve = async () => { if (!selected || factStatus?.status === "missing") return; const result = await run(() => api(`/projects/${slug}/scripts/${selected}/approve`, { method: "POST" }), "Script approved and locked"); if (result) refresh(); };
  const versions = scripts.data?.versions || [];
  const chosen = versions.find((item: any) => item.version === selected);
  const approved = scripts.data?.approved;
  const sources = research.data?.sources || [];
  const claimStatuses = [["requires_human_review", "Needs review"], ["verified", "Verified"], ["partially_verified", "Partially verified"], ["unsupported", "Unsupported"], ["contradicted", "Contradicted"], ["outdated", "Outdated"], ["opinion", "Opinion"]] as const;
  const updateClaim = (index: number, key: string, value: any) => setClaimDrafts((current) => current.map((claim, i) => i === index ? { ...claim, [key]: value } : claim));
  const addClaim = () => setClaimDrafts((current) => [...current, { statement: "", status: "requires_human_review", evidence_source_ids: [], notes: "", recommended_correction: null }]);
  const seedResearchClaims = () => setClaimDrafts((research.data?.package?.factual_claims || []).map((claim: any) => ({
    statement: claim.statement, status: "requires_human_review", evidence_source_ids: [], notes: "", recommended_correction: null,
  })));
  return <div className="content-wrap"><SectionTitle eyebrow="Narration" title="Script Studio" description="Write, autosave, version and approve narration without changing prior drafts." actions={<span className="save-indicator"><span className={`status-dot ${autosaveState === "Autosaved" ? "green" : "amber"}`} />{autosaveState}</span>} />
    <div className="editor-layout"><Panel className="script-editor-panel" title="Working draft" subtitle="Your text is autosaved to a separate editor buffer"><div className="script-fields"><div className="form-row"><TextInput label="Title" value={buffer.title} onChange={(value) => update("title", value)} placeholder="A clear video title" /><TextInput label="Topic" value={buffer.topic} onChange={(value) => update("topic", value)} placeholder="What is this video about?" /></div><div className="form-row three"><TextInput label="Language" value={buffer.language} onChange={(value) => update("language", value)} /><TextInput label="Audience" value={buffer.audience} onChange={(value) => update("audience", value)} /><TextInput label="Tone" value={buffer.tone} onChange={(value) => update("tone", value)} /></div><TextInput label="Opening hook" value={buffer.hook} onChange={(value) => update("hook", value)} placeholder="Optional first line" /><label className="field script-text-field"><span>Voiceover script</span><textarea value={buffer.narration_text} onChange={(event) => update("narration_text", event.target.value)} placeholder="Write your narration here…" rows={18} /><small>{wordCount.toLocaleString()} words <span>·</span> roughly {formatDuration(duration)} at 150 words per minute</small></label><div className="editor-footer"><span>Only “Create draft version” writes a new script artifact.</span><Button variant="primary" onClick={() => void saveVersion()} disabled={!buffer.title.trim() || !buffer.topic.trim() || !buffer.narration_text.trim()} icon={<Plus size={15} />}>Create draft version</Button></div></div></Panel>
      <div className="editor-side"><Panel title="Version history" subtitle="Immutable draft artifacts"><div className="version-list">{versions.length ? [...versions].reverse().map((version: any) => <button key={version.version} className={`version-row ${selected === version.version ? "selected" : ""}`} onClick={() => { setSelected(version.version); setBuffer({ title: version.title, topic: version.topic, narration_text: version.narration_text, language: version.language, audience: version.target_audience, tone: version.tone, hook: version.hook }); }}><span className="version-number">{version.version}</span><span><b>{version.title}</b><small>{version.word_count} words · {formatDate(version.created_at)}</small></span><Badge tone={version.approval_status === "approved" ? "green" : "neutral"}>{version.approval_status}</Badge></button>) : <EmptyState title="No saved versions" detail="Create a draft version to add it to project history." />}</div></Panel>
        <Panel title="Fact-check gate" subtitle={chosen ? `Review claims for draft ${chosen.version}` : "Save a draft version first"}><div className="fact-check-status">{factStatus?.status === "missing" ? <Badge tone="amber">Not reviewed</Badge> : <Badge tone={factStatus?.overall_status === "fact_check_complete" ? "green" : "blue"}>{factStatus?.overall_status || "Select a draft"}</Badge>}{chosen?.fact_check_status && <span>{chosen.fact_check_status.replaceAll("_", " ")}</span>}</div>
          {selected && <div className="manual-claims">
            <div className="claim-editor-actions"><Button variant="quiet" onClick={seedResearchClaims} disabled={!research.data?.package?.factual_claims?.length} icon={<RefreshCw size={14} />}>Load research claims</Button><Button variant="quiet" onClick={addClaim} icon={<Plus size={14} />}>Add claim</Button></div>
            {claimDrafts.map((claim: any, index: number) => <div className="manual-claim-card" key={`${selected}-${index}`}>
              <label className="field"><span>Claim {index + 1}</span><textarea rows={2} value={claim.statement} onChange={(event) => updateClaim(index, "statement", event.target.value)} placeholder="Enter a factual statement or mark it as an opinion." /></label>
              <div className="form-row claim-meta-row"><label className="field"><span>Assessment</span><select value={claim.status} onChange={(event) => updateClaim(index, "status", event.target.value)}>{claimStatuses.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
                <label className="field"><span>Evidence sources</span><select multiple value={claim.evidence_source_ids || []} onChange={(event) => updateClaim(index, "evidence_source_ids", Array.from(event.target.selectedOptions, (option) => option.value))}>{sources.map((source: any) => <option key={source.source_id} value={source.source_id}>{source.title}</option>)}</select></label></div>
              <label className="field"><span>Review notes</span><textarea rows={2} value={claim.notes || ""} onChange={(event) => updateClaim(index, "notes", event.target.value)} placeholder="What in the source supports or challenges this claim?" /></label>
              <label className="field"><span>Recommended correction (optional)</span><textarea rows={2} value={claim.recommended_correction || ""} onChange={(event) => updateClaim(index, "recommended_correction", event.target.value || null)} placeholder="Suggested accurate wording" /></label>
              <Button variant="quiet" onClick={() => setClaimDrafts((current) => current.filter((_, i) => i !== index))} icon={<X size={14} />}>Remove claim</Button>
            </div>)}
            <div className="subtle-callout"><ShieldCheck size={15} />Verified, partially verified, contradicted and outdated claims require at least one source reference. Opinion claims may be uncited.</div>
            <Button variant="primary" onClick={() => void saveFactCheck()} disabled={!claimDrafts.length || claimDrafts.some((claim) => !claim.statement.trim())} icon={<Check size={15} />}>Save fact-check version</Button>
          </div>}
          <div className="approval-block"><div><ShieldCheck size={16} /><span>Approval requires a completed fact-check with no unsupported or contradicted claims.</span></div><Button variant="primary" onClick={() => void approve()} disabled={!selected || factStatus?.status === "missing" || factStatus?.overall_status !== "fact_check_complete"} icon={<BadgeCheck size={15} />}>Approve selected draft</Button></div>
        </Panel>
        {approved && <div className="approval-banner"><Badge tone="green">Approved · {approved.version}</Badge><span>This immutable script is bound to audio and scene artifacts.</span></div>}
      </div></div>
    <div className="subtle-callout"><CircleHelp size={16} />Script drafting is manual in this app. It does not call an AI writing provider or make claims from uncited research.</div>
  </div>;
}

function VoicePage({ slug, refreshKey, run, watchJob, navigate, audioMode = false }: PageProps & { audioMode?: boolean }) {
  const resource = useResource<any>(`/projects/${slug}/audio`, refreshKey);
  const [voice, setVoice] = useState(""); const [model, setModel] = useState(""); const [speed, setSpeed] = useState("1"); const [language, setLanguage] = useState("en");
  const [guidance, setGuidance] = useState("2"); const [retries, setRetries] = useState("2"); const [force, setForce] = useState(false); const [playbackRate, setPlaybackRate] = useState("1");
  const generate = async () => {
    const job = await run(() => api<Job>(`/projects/${slug}/audio/generate`, jsonBody({ voice: voice || null, model: model || null, speed: Number(speed), guidance_scale: Number(guidance), language, retries: Number(retries), force })), "Narration job queued");
    if (job) watchJob(job as Job);
  };
  const importFile = async (file: File) => { const body = new FormData(); body.append("file", file); const result = await run(() => api(`/projects/${slug}/audio/import`, { method: "POST", body }), "Narration imported and inspected"); if (result) resource.reload(); };
  const artifacts = resource.data?.artifacts || [];
  return <div className="content-wrap"><SectionTitle eyebrow={audioMode ? "Audio" : "Narration"} title={audioMode ? "Audio Studio" : "Voice Studio"} description="Generate or import narration using supported provider settings. Source audio remains immutable." />
    <div className="two-col voice-layout"><Panel title="VoiceStudio local provider" subtitle="Uses the approved script through the documented local API"><div className="provider-status-row"><span className="provider-avatar"><AudioLines size={18} /></span><div><b>VoiceStudio</b><span>Local speech API · WAV output</span></div><Badge tone={resource.data?.provider?.available ? "green" : "amber"}>{resource.data?.provider?.available ? "Connected" : "Check provider"}</Badge></div>
      <div className="form-row"><TextInput label="Voice ID" value={voice} onChange={setVoice} placeholder="Use configured default" /><TextInput label="Model" value={model} onChange={setModel} placeholder="Use configured default" /></div><div className="form-row three"><TextInput label="Speed" value={speed} onChange={setSpeed} type="number" /><TextInput label="Guidance scale" value={guidance} onChange={setGuidance} type="number" /><TextInput label="Language" value={language} onChange={setLanguage} /></div><div className="form-row"><TextInput label="Retries" value={retries} onChange={setRetries} type="number" /><label className="check-field"><input type="checkbox" checked={force} onChange={(event) => setForce(event.target.checked)} /><span>Force a new version</span><small>Existing narration is preserved either way.</small></label></div>
      <div className="provider-actions"><Button variant="primary" onClick={() => void generate()} icon={<Sparkles size={15} />}>Generate narration</Button><FilePicker accept=".wav,.mp3,.m4a,.aac,.flac,.ogg" label="Import audio" onFiles={(files) => void importFile(files[0])} /></div><div className="notice-box"><ShieldCheck size={15} /><span>Pitch, emotion, pronunciation overrides and section regeneration are not exposed by the configured VoiceStudio API.</span></div>
    </Panel><Panel title="Narration history" subtitle={`${artifacts.length} registered audio version${artifacts.length === 1 ? "" : "s"}`} actions={<label className="small-select"><span>Preview speed</span><select value={playbackRate} onChange={(event) => setPlaybackRate(event.target.value)}><option value="0.75">0.75×</option><option value="1">1×</option><option value="1.25">1.25×</option><option value="1.5">1.5×</option></select></label>}>{resource.loading ? <Loading /> : artifacts.length ? <div className="audio-list">{[...artifacts].reverse().map((item: any) => <AudioCard key={item.audio_id} artifact={item} playbackRate={Number(playbackRate)} />)}</div> : <EmptyState icon={<AudioLines size={19} />} title="No narration yet" detail="Approve a script before generating, or import a locally recorded narration file." />}</Panel></div>
    {audioMode && <AudioMixStudio slug={slug} refreshKey={refreshKey} run={run} navigate={navigate} />}
  </div>;
}

function AudioCard({ artifact, playbackRate }: { artifact: any; playbackRate: number }) {
  const [ref, setRef] = useState<HTMLAudioElement | null>(null);
  useEffect(() => { if (ref) ref.playbackRate = playbackRate; }, [ref, playbackRate]);
  const technical = artifact.technical_metadata || {};
  return <div className="audio-card"><div className="audio-card-top"><span className="audio-wave-icon"><AudioLines size={17} /></span><div><b>{artifact.original_filename}</b><span>{formatDuration(technical.duration_seconds)} · {technical.codec || "audio"} · {technical.sample_rate_hz ? `${(technical.sample_rate_hz / 1000).toFixed(1)} kHz` : "sample rate unknown"}</span></div><Badge tone={toneFor(technical.inspection_status)}>{technical.inspection_status}</Badge></div><audio ref={setRef} src={artifact.file_url} controls preload="none" /><div className="audio-card-meta"><span>{artifact.provider?.provider || "manual import"}</span><span>Script {artifact.script_version || "unbound"}</span><span>{artifact.sha256?.slice(0, 12)}</span></div></div>;
}

function AudioMixStudio({ slug, refreshKey, run, navigate }: { slug: string; refreshKey: number; run: PageProps["run"]; navigate: PageProps["navigate"] }) {
  const resource = useResource<any>(`/projects/${slug}/audio/mix`, refreshKey);
  const assetsResource = useResource<any>(`/projects/${slug}/assets?kind=music`, refreshKey);
  const effectsResource = useResource<any>(`/projects/${slug}/assets?kind=sound_effect`, refreshKey);
  const [tracks, setTracks] = useState<any[]>([]);
  const [assetType, setAssetType] = useState<"music" | "sound_effect">("music");
  useEffect(() => { if (resource.data?.tracks) setTracks(resource.data.tracks.map((item: any) => ({ ...item }))); }, [resource.data]);
  const upload = async (file: File) => {
    const body = new FormData(); body.append("file", file); body.append("asset_type", assetType); body.append("asset_source", "manual_upload");
    await run(() => api(`/projects/${slug}/assets`, { method: "POST", body }), `${assetType === "music" ? "Music" : "Sound effect"} registered for review`);
    assetsResource.reload(); effectsResource.reload();
  };
  const addTrack = (asset: any) => {
    const id = globalThis.crypto?.randomUUID?.() || `track-${Date.now()}-${Math.random().toString(16).slice(2)}`;
    const isMusic = asset.asset_type === "music";
    setTracks((current) => [...current, {
      track_id: id, asset_id: asset.asset_id, asset_type: asset.asset_type, start_seconds: 0,
      source_start_seconds: 0, source_end_seconds: null, volume: isMusic ? 0.2 : 1,
      fade_in_seconds: isMusic ? 1 : 0, fade_out_seconds: isMusic ? 1 : 0,
      loop: isMusic, muted: false,
    }]);
  };
  const updateTrack = (index: number, key: string, value: any) => setTracks((current) => current.map((item, i) => i === index ? { ...item, [key]: value } : item));
  const save = async () => {
    const result = await run(() => api(`/projects/${slug}/audio/mix`, jsonBody({ tracks })), "Versioned music and sound-effect mix saved for Remotion");
    if (result) resource.reload();
  };
  const available = [...(assetsResource.data?.assets || []), ...(effectsResource.data?.assets || [])];
  const attached = new Set(tracks.map((item) => item.asset_id));
  return <div className="audio-mix-layout">
    <Panel title="Music and sound effects" subtitle="Uploads are registered as unreviewed assets. Review each asset before adding it to a render mix." actions={<div className="audio-upload-actions"><SelectInput label="Asset type" value={assetType} onChange={(value) => setAssetType(value as "music" | "sound_effect")} options={[["music", "Music"], ["sound_effect", "Sound effect"]]} /><FilePicker accept=".wav,.mp3,.m4a,.aac,.flac,.ogg" label="Add audio file" onFiles={(files) => void upload(files[0])} /></div>}>
      {available.length ? <div className="mix-asset-list">{available.map((asset: any) => <div className="mix-asset-row" key={asset.asset_id}><span className="audio-wave-icon"><Music2 size={16} /></span><div><b>{asset.original_filename}</b><span>{asset.asset_type.replaceAll("_", " ")} · {formatDuration(asset.metadata?.duration)} · {asset.metadata?.streams?.find((stream: any) => stream.codec_type === "audio")?.codec_name || "audio"}</span></div><audio src={asset.file_url} controls preload="none" /><Badge tone={toneFor(asset.effective_review_status)}>{asset.effective_review_status}</Badge>{asset.effective_review_status === "approved" && ["valid", "valid_with_warnings"].includes(asset.validation_status) ? <Button variant="quiet" disabled={attached.has(asset.asset_id)} onClick={() => addTrack(asset)} icon={<Plus size={14} />}>Add to mix</Button> : asset.validation_status === "invalid" || asset.validation_status === "missing" ? <Badge tone="red">{asset.validation_status}</Badge> : <Button variant="quiet" onClick={() => navigate(`${slug}/review`)}>Review first</Button>}</div>)}</div> : <EmptyState icon={<Music2 size={19} />} title="No music or effects registered" detail="Upload a supported audio file. The new asset must be reviewed before it can be used in a render." />}
      <div className="subtle-callout"><ShieldCheck size={15} />Original files and narration remain unchanged. Mix edits are stored as new timeline versions.</div>
    </Panel>
    <Panel title="Versioned audio mix" subtitle={`Mix ${resource.data?.version || "not saved"} · timeline duration ${formatDuration(resource.data?.duration_seconds)}`} actions={<Button variant="primary" onClick={() => void save()} disabled={!resource.data || !!resource.data?.error} icon={<Check size={15} />}>Save mix version</Button>}>
      {resource.error && <div className="inline-callout error"><X size={14} />{resource.error}</div>}
      {resource.data?.error && <div className="inline-callout error"><X size={14} />{resource.data.error}</div>}
      {tracks.length ? <div className="mix-track-list">{tracks.map((track, index) => {
        const asset = available.find((item: any) => item.asset_id === track.asset_id);
        return <div className="mix-track-card" key={track.track_id}><div className="mix-track-heading"><span className="timeline-index">{String(index + 1).padStart(2, "0")}</span><div><b>{asset?.original_filename || track.asset_id}</b><span>{track.asset_type.replaceAll("_", " ")}</span></div><Button variant="quiet" onClick={() => setTracks((current) => current.filter((_, i) => i !== index))} icon={<X size={14} />}>Remove</Button></div>
          <div className="form-row three"><TextInput label="Track starts at (seconds)" type="number" value={track.start_seconds} onChange={(value) => updateTrack(index, "start_seconds", Number(value))} /><TextInput label="Source in (seconds)" type="number" value={track.source_start_seconds} onChange={(value) => updateTrack(index, "source_start_seconds", Number(value))} /><TextInput label="Source out (blank = file end)" type="number" value={track.source_end_seconds ?? ""} onChange={(value) => updateTrack(index, "source_end_seconds", value ? Number(value) : null)} /></div>
          <div className="form-row three"><TextInput label="Volume (0–2)" type="number" value={track.volume} onChange={(value) => updateTrack(index, "volume", Number(value))} /><TextInput label="Fade in (seconds)" type="number" value={track.fade_in_seconds} onChange={(value) => updateTrack(index, "fade_in_seconds", Number(value))} /><TextInput label="Fade out (seconds)" type="number" value={track.fade_out_seconds} onChange={(value) => updateTrack(index, "fade_out_seconds", Number(value))} /></div>
          <div className="mix-track-options"><label className="check-field"><input type="checkbox" checked={track.loop} onChange={(event) => updateTrack(index, "loop", event.target.checked)} /><span>Loop to narration end</span><small>Supported by the Remotion composition.</small></label><label className="check-field"><input type="checkbox" checked={track.muted} onChange={(event) => updateTrack(index, "muted", event.target.checked)} /><span>Mute track</span><small>Saved as a new mix version.</small></label></div>
        </div>;
      })}</div> : <EmptyState icon={<AudioLines size={19} />} title="No tracks in this mix" detail="Add an approved music or sound-effect asset above, then adjust its position, trim, fades and volume." />}
      <div className="subtle-callout"><CircleHelp size={15} />Tracks use narration duration as the project timeline. Ducking, loudness normalization, waveform editing and multitrack preview are not implemented.</div>
    </Panel>
  </div>;
}

function ScenesPage({ slug, refreshKey, navigate, run }: PageProps) {
  const resource = useResource<any>(`/projects/${slug}/scenes`, refreshKey);
  const scripts = useResource<any>(`/projects/${slug}/scripts`, refreshKey);
  const data = resource.data;
  const plan = data?.plan;
  const approved = scripts.data?.approved;
  const [draft, setDraft] = useState<any[] | null>(null);
  const [styleNotes, setStyleNotes] = useState("");
  const splitSentences = (text: string) => (text.match(/[^.!?]+[.!?]+|[^.!?]+$/g) || [text]).map((value) => value.trim()).filter(Boolean);
  const beginDraft = () => {
    if (plan) {
      const titleByScene = Object.fromEntries(plan.narrative_sections.map((section: any) => [section.scene_id, section.title]));
      setDraft(plan.shots.map((shot: any) => ({
        scene_title: titleByScene[shot.scene_id] || shot.scene_id, narration_text: shot.narration_text,
        visual_description: shot.visual_description, camera_framing: shot.camera_framing,
        camera_movement: shot.camera_movement, lighting: shot.lighting,
        environment: shot.environment, importance_score: shot.importance_score,
      })));
      const style = (data.continuity || []).find((item: any) => (plan.continuity_references || []).includes(item.continuity_id));
      setStyleNotes(style?.description || "");
    } else if (approved?.narration_text) {
      setDraft(splitSentences(approved.narration_text).map((narration_text, index) => ({
        scene_title: `Scene ${index + 1}`, narration_text,
        visual_description: `Visualize this narration beat: ${narration_text}`,
        camera_framing: "Vertical medium shot", camera_movement: "Slow, steady camera movement",
        lighting: "Soft natural light", environment: "A setting that clearly represents the narration",
        importance_score: 6,
      })));
      setStyleNotes("");
    }
  };
  const updateShot = (index: number, key: string, value: any) => setDraft((current) => current?.map((shot, i) => i === index ? { ...shot, [key]: value } : shot) || null);
  const moveShot = (index: number, shift: -1 | 1) => setDraft((current) => {
    if (!current) return current;
    const target = index + shift;
    if (target < 0 || target >= current.length) return current;
    const next = [...current]; [next[index], next[target]] = [next[target], next[index]]; return next;
  });
  const savePlan = async () => {
    if (!draft) return;
    const result = await run(() => api(`/projects/${slug}/scenes`, { method: "POST", body: JSON.stringify({ style_notes: styleNotes, shots: draft }) }), "Validated scene plan version created");
    if (result) { setDraft(null); resource.reload(); }
  };
  const draftComplete = Boolean(styleNotes.trim() && draft?.length && draft.every((shot) => shot.scene_title.trim() && shot.narration_text.trim() && shot.visual_description.trim() && shot.camera_framing.trim() && shot.camera_movement.trim() && shot.lighting.trim() && shot.environment.trim()));
  return <div className="content-wrap"><SectionTitle eyebrow="Storyboard" title="Scene Planner" description="Edit a versioned, script-bound storyboard. Timing remains an estimate until narration is rendered." actions={<>{plan && <Badge tone="green">Plan {plan.version} · {plan.approval_status}</Badge>}<Button variant={plan ? "secondary" : "primary"} onClick={beginDraft} disabled={!plan && !approved}>{plan ? "Create plan version" : "Build scene plan"}</Button></>} />
    {!plan && !draft ? <EmptyState icon={<PanelsTopLeft size={20} />} title="No validated scene plan" detail={approved ? `Start from the approved script. Sentence splits and visual directions are editable starting points.` : "Approve a script first, then build a manual scene plan here."} action={!approved && <Button variant="secondary" onClick={() => navigate(`${slug}/script`)}>Open Script Studio</Button>} /> : null}
    {draft && <Panel title={plan ? `Create plan version from ${plan.version}` : "Build from approved narration"} subtitle="Sentence splits and visual directions are editable starting points. Saving creates a new immutable, checksum-bound plan." actions={<Button variant="quiet" onClick={() => setDraft(null)}>Cancel</Button>}>
      <label className="field"><span>Project visual style and continuity</span><textarea rows={2} value={styleNotes} onChange={(event) => setStyleNotes(event.target.value)} placeholder="Describe the style and visual details that should stay consistent across shots." /></label>
      <div className="scene-editor-list">{draft.map((shot, index) => <article className="scene-editor-card" key={`scene-draft-${index}`}>
        <div className="scene-editor-head"><div><span className="shot-order">{String(index + 1).padStart(2, "0")}</span><b>Shot {index + 1}</b></div><div className="order-controls"><button className="icon-button" title="Move up" disabled={index === 0} onClick={() => moveShot(index, -1)}><ArrowUp size={14} /></button><button className="icon-button" title="Move down" disabled={index === draft.length - 1} onClick={() => moveShot(index, 1)}><ArrowDown size={14} /></button><button className="icon-button" title="Remove shot" disabled={draft.length <= 1} onClick={() => setDraft((current) => current?.filter((_, i) => i !== index) || null)}><X size={14} /></button></div></div>
        <TextInput label="Scene title" value={shot.scene_title} onChange={(value) => updateShot(index, "scene_title", value)} />
        <label className="field"><span>Narration segment</span><textarea rows={2} value={shot.narration_text} onChange={(event) => updateShot(index, "narration_text", event.target.value)} /></label>
        <label className="field"><span>Visual description</span><textarea rows={2} value={shot.visual_description} onChange={(event) => updateShot(index, "visual_description", event.target.value)} /></label>
        <div className="form-row"><TextInput label="Environment" value={shot.environment} onChange={(value) => updateShot(index, "environment", value)} /><TextInput label="Camera framing" value={shot.camera_framing} onChange={(value) => updateShot(index, "camera_framing", value)} /></div>
        <div className="form-row three"><TextInput label="Camera movement" value={shot.camera_movement} onChange={(value) => updateShot(index, "camera_movement", value)} /><TextInput label="Lighting" value={shot.lighting} onChange={(value) => updateShot(index, "lighting", value)} /><TextInput label="Importance (1–10)" type="number" value={shot.importance_score} onChange={(value) => updateShot(index, "importance_score", Number(value))} /></div>
      </article>)}</div>
      <div className="panel-foot"><Button onClick={() => setDraft((current) => current ? [...current, { scene_title: `Scene ${current.length + 1}`, narration_text: "", visual_description: "", camera_framing: "Vertical medium shot", camera_movement: "Slow, steady camera movement", lighting: "Soft natural light", environment: "", importance_score: 6 }] : current)} icon={<Plus size={14} />}>Add shot</Button><Button variant="primary" onClick={() => void savePlan()} disabled={!draftComplete} icon={<Check size={15} />}>Validate and save plan</Button></div>
    </Panel>}
    {plan && !draft && <><div className="scene-summary"><div><span>Approved narration</span><b>{plan.script_version}</b></div><div><span>Estimated duration</span><b>{formatDuration(plan.estimated_total_duration)}</b></div><div><span>Scenes</span><b>{plan.narrative_sections.length}</b></div><div><span>Shots</span><b>{plan.shots.length}</b></div><div><span>Timing basis</span><b>{plan.timing_basis.replaceAll("_", " ")}</b></div></div><Panel title="Storyboard" subtitle="Shot order and original scene timing"><div className="shot-grid">{plan.shots.map((shot: any) => <article className="shot-card" key={shot.shot_id}><div className="shot-card-head"><span className="shot-order">{String(shot.order).padStart(2, "0")}</span><div><b>{shot.shot_id}</b><small>{shot.scene_id} · {shot.shot_type.replaceAll("_", " ")}</small></div><Badge tone={shot.asset_source === "flow_generated" ? "blue" : "neutral"}>{shot.asset_source.replaceAll("_", " ")}</Badge></div><p className="shot-visual">{shot.visual_description}</p><div className="shot-details"><span><small>Camera</small>{shot.camera_framing} · {shot.camera_movement}</span><span><small>Light</small>{shot.lighting}</span><span><small>Estimated</small>{formatDuration(shot.estimated_duration)}</span></div><div className="shot-narration">“{shot.narration_text}”</div></article>)}</div></Panel><Panel title="Continuity registry" subtitle="Project entities and stable visual details"><div className="continuity-grid">{(data.continuity || []).map((item: any) => <div className="continuity-card" key={item.continuity_id}><Badge>{item.entity_type}</Badge><b>{item.continuity_id}</b><p>{item.description}</p>{Object.entries(item.attributes || {}).length > 0 && <small>{Object.entries(item.attributes).map(([key, value]) => `${key}: ${value}`).join(" · ")}</small>}</div>)}</div></Panel></>}
  </div>;
}

function ReferencesPage(props: PageProps) {
  return <MediaPage {...props} fixedType="reference_image" />;
}

function FlowPage({ slug, refreshKey, run, navigate }: PageProps) {
  const resource = useResource<any>(`/projects/${slug}/flow`, refreshKey);
  const scenesResource = useResource<any>(`/projects/${slug}/scenes`, refreshKey);
  const assetsResource = useResource<any>(`/projects/${slug}/assets`, refreshKey);
  const data = resource.data;
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [filenames, setFilenames] = useState<Record<string, string>>({});
  const [editing, setEditing] = useState<Record<string, { prompt_text: string; negative_prompt: string }>>({});
  const [expanded, setExpanded] = useState<string | null>(null);
  const prompts = data?.package?.prompts || [];
  const records = data?.records || [];
  const transitions = data?.transitions || [];
  const assets = assetsResource.data?.assets || [];
  const stateFor = (prompt: any) => {
    const record = [...records].reverse().find((item: any) => item.shot_id === prompt.shot_id && item.prompt_version === prompt.prompt_version);
    let status = prompt.generation_status || "planned";
    for (const event of transitions) {
      const eventVersion = event.prompt_version;
      const versionMatches = eventVersion == null
        ? prompt.prompt_version === "001"
        : eventVersion === prompt.prompt_version;
      if ((record && event.record_id === record.record_id)
        || (!record && event.record_id == null && event.shot_id === prompt.shot_id
          && versionMatches)) status = event.to_status;
    }
    return { status, record };
  };
  const doTransition = async (prompt: any, status: string) => {
    const note = notes[prompt.shot_id] || (status === "ready_for_flow" ? "Prepared for manual Flow submission from the web studio." : "Confirmed manually in Google Flow.");
    const filename = filenames[prompt.shot_id];
    const result = await run(() => api(`/projects/${slug}/flow/shots/${prompt.shot_id}/transition`, jsonBody({ status, notes: note, downloaded_filename: status === "downloaded" ? filename : null })), `Shot ${prompt.shot_id} updated to ${status.replaceAll("_", " ")}`);
    if (result) { resource.reload(); }
  };
  const recordSubmission = async (prompt: any) => {
    const result = await run(() => api(`/projects/${slug}/flow/shots/${prompt.shot_id}/record`, jsonBody({ model: "Google Flow", notes: notes[prompt.shot_id] || "Prompt submission confirmed manually in Flow." })), "Manual Flow submission recorded");
    if (result) resource.reload();
  };
  const editPrompt = async (prompt: any) => {
    const edit = editing[prompt.shot_id] || { prompt_text: prompt.prompt_text, negative_prompt: prompt.negative_prompt || "" };
    const result = await run(() => api(`/projects/${slug}/flow/prompts/${prompt.shot_id}`, { method: "PUT", body: JSON.stringify(edit) }), `Prompt version saved for ${prompt.shot_id}`);
    if (result) { setEditing((old) => { const next = { ...old }; delete next[prompt.shot_id]; return next; }); resource.reload(); }
  };
  const buildPromptPackage = async () => {
    const result = await run(() => api(`/projects/${slug}/flow/prompts/generate`, { method: "POST" }), "Prompt package version created from the current scene plan");
    if (result) resource.reload();
  };
  const uploadClip = async (prompt: any, record: any, file: File) => {
    const body = new FormData(); body.append("file", file); body.append("asset_type", "flow_video"); body.append("asset_source", "flow_generated"); body.append("shot_id", prompt.shot_id); body.append("attempt_id", record.record_id); body.append("notes", "Imported from the Flow Prompt Studio.");
    const result = await run(() => api(`/projects/${slug}/assets`, { method: "POST", body }), "Flow clip registered; it still needs explicit review");
    if (result) assetsResource.reload();
  };
  const copyPrompt = async (prompt: any) => { await navigator.clipboard.writeText(prompt.prompt_text); };
  const downloadPrompt = (prompt: any) => { const blob = new Blob([prompt.prompt_text], { type: "text/plain" }); const url = URL.createObjectURL(blob); const link = document.createElement("a"); link.href = url; link.download = `${prompt.shot_id}-prompt-${prompt.prompt_version}.txt`; link.click(); URL.revokeObjectURL(url); };
  const downloadAll = () => { const blob = new Blob([JSON.stringify(data.package, null, 2)], { type: "application/json" }); const url = URL.createObjectURL(blob); const link = document.createElement("a"); link.href = url; link.download = `flow-prompts-${data.package.version}.json`; link.click(); URL.revokeObjectURL(url); };
  return <div className="content-wrap"><SectionTitle eyebrow="Manual generation workflow" title="Flow Prompt Studio" description="Build editable prompt drafts from the validated scene plan, then record only actions you confirmed in Flow." actions={<><a className="button secondary" href="https://labs.google/fx/tools/flow" target="_blank" rel="noreferrer"><ExternalLink size={15} />Open Google Flow</a>{scenesResource.data?.plan && <Button variant="primary" onClick={() => void buildPromptPackage()} icon={<WandSparkles size={14} />}>{data?.package ? "Create prompt version" : "Build prompt drafts"}</Button>}{data?.package && <Button onClick={downloadAll} icon={<Download size={14} />}>Export prompt package</Button>}</>} />
    <div className="flow-notice"><div className="flow-brand">G</div><div><b>Clip generation and download are manual.</b><span>Open Flow, submit a prompt, wait for generation, download the clip and return here to record each confirmed step. This app does not automate Flow.</span></div><Badge tone="amber">Manual provider</Badge></div>
    {!prompts.length ? <EmptyState icon={<WandSparkles size={19} />} title="No Flow prompt package" detail={scenesResource.data?.plan ? "Build editable drafts from the current scene plan. Review every prompt before manual submission to Flow." : "Create and validate a scene plan first."} action={!scenesResource.data?.plan && <Button variant="secondary" onClick={() => navigate(`${slug}/scenes`)}>Open Scene Planner</Button>} /> : <><div className="flow-toolbar"><div><Badge tone="blue">Package {data.package.version}</Badge><span>{prompts.length} generated shots</span></div><span>Flow prompts remain mapped to their shot IDs and current plan version.</span></div><div className="flow-list">{prompts.map((prompt: any) => {
      const { status, record } = stateFor(prompt);
      const registered = assets.filter((item: any) => item.shot_id === prompt.shot_id && item.generation_attempt_id === record?.record_id);
      const currentEdit = editing[prompt.shot_id] || { prompt_text: prompt.prompt_text, negative_prompt: prompt.negative_prompt || "" };
      const isEdited = Boolean(editing[prompt.shot_id]);
      return <article className="flow-shot" key={prompt.shot_id}><div className="flow-shot-header"><div className="flow-shot-id"><span className="shot-order">{String(prompts.indexOf(prompt) + 1).padStart(2, "0")}</span><div><b>{prompt.shot_id}</b><span>Prompt {prompt.prompt_version} · {formatDuration(prompt.estimated_duration)} · {prompt.aspect_ratio}</span></div></div><Badge tone={toneFor(status)}>{status.replaceAll("_", " ")}</Badge><button className="icon-button" onClick={() => setExpanded((old) => old === prompt.shot_id ? null : prompt.shot_id)} title="Expand prompt"><ChevronDown size={16} /></button></div>
        <div className="flow-prompt-content"><div className="prompt-meta"><Badge>{prompt.quality_tier} priority</Badge>{prompt.requested_resolution && <Badge>{prompt.requested_resolution}</Badge>}{prompt.model_or_generation_mode && <Badge>{prompt.model_or_generation_mode}</Badge>}</div>{expanded === prompt.shot_id ? <><label className="field"><span>Video prompt</span><textarea rows={6} value={currentEdit.prompt_text} onChange={(event) => setEditing((old) => ({ ...old, [prompt.shot_id]: { ...currentEdit, prompt_text: event.target.value } }))} /></label><label className="field"><span>Negative prompt</span><textarea rows={2} value={currentEdit.negative_prompt} onChange={(event) => setEditing((old) => ({ ...old, [prompt.shot_id]: { ...currentEdit, negative_prompt: event.target.value } }))} /></label><div className="prompt-actions"><Button onClick={() => void copyPrompt({ ...prompt, prompt_text: currentEdit.prompt_text })}>Copy prompt</Button><Button onClick={() => downloadPrompt({ ...prompt, prompt_text: currentEdit.prompt_text })} icon={<Download size={14} />}>Download</Button><Button variant="primary" disabled={!isEdited || !currentEdit.prompt_text.trim()} onClick={() => void editPrompt(prompt)}>Save prompt version</Button></div></> : <><p className="prompt-copy">{prompt.prompt_text}</p>{prompt.negative_prompt && <div className="negative-line"><b>Avoid</b><span>{prompt.negative_prompt}</span></div>}<div className="prompt-actions"><Button onClick={() => void copyPrompt(prompt)}>Copy prompt</Button><Button onClick={() => downloadPrompt(prompt)} icon={<Download size={14} />}>Download</Button><Button onClick={() => setExpanded(prompt.shot_id)} icon={<Pencil size={14} />}>Edit version</Button></div></>}
          <div className="flow-operation"><div className="flow-operation-input"><label className="field"><span>Confirmation note</span><input value={notes[prompt.shot_id] || ""} onChange={(event) => setNotes((old) => ({ ...old, [prompt.shot_id]: event.target.value }))} placeholder="What did you confirm in Flow?" /></label>{status === "generated" && <label className="field"><span>Downloaded filename</span><input value={filenames[prompt.shot_id] || ""} onChange={(event) => setFilenames((old) => ({ ...old, [prompt.shot_id]: event.target.value }))} placeholder="shot-001.mp4" /></label>}</div><div className="flow-actions">{status === "planned" && <Button variant="primary" onClick={() => void doTransition(prompt, "ready_for_flow")}>Mark ready for Flow</Button>}{status === "ready_for_flow" && <Button variant="primary" onClick={() => void recordSubmission(prompt)}>Confirm submission</Button>}{status === "submitted_manually" && <Button variant="primary" onClick={() => void doTransition(prompt, "generated")}>Confirm generated in Flow</Button>}{status === "generated" && <Button variant="primary" disabled={!filenames[prompt.shot_id]?.trim()} onClick={() => void doTransition(prompt, "downloaded")}>Confirm download</Button>}{status === "downloaded" && <Button variant="primary" onClick={() => void doTransition(prompt, "reviewing")}>Start review</Button>}{status === "reviewing" && record && <FilePicker accept=".mp4,.mov,.webm" label="Import downloaded clip" onFiles={(files) => void uploadClip(prompt, record, files[0])} />}{status === "retry_pending" && <Button variant="primary" onClick={() => void doTransition(prompt, "ready_for_flow")}>Retry in Flow</Button>}{status === "failed" && <Button onClick={() => void doTransition(prompt, "retry_pending")}>Mark retry pending</Button>}</div></div>
          {registered.length > 0 && <div className="flow-registered"><Badge tone="green">{registered.length} registered</Badge><span>{registered.map((item: any) => item.original_filename).join(", ")} · open Review Studio to approve</span></div>}
        </div></article>;
    })}</div></>}
  </div>;
}

function MediaPage({ slug, refreshKey, run, fixedType }: PageProps & { fixedType?: string }) {
  const resource = useResource<any>(`/projects/${slug}/assets`, refreshKey);
  const [query, setQuery] = useState(""); const [type, setType] = useState(fixedType || ""); const [shot, setShot] = useState(""); const [selected, setSelected] = useState<string | null>(null);
  const assets = resource.data?.assets || [];
  const displayed = assets.filter((item: any) => (!type || item.asset_type === type) && (!query || `${item.original_filename} ${item.shot_id || ""} ${item.notes || ""}`.toLowerCase().includes(query.toLowerCase())));
  const uploadFiles = async (files: FileList) => {
    for (const file of Array.from(files)) {
      const extension = file.name.split(".").pop()?.toLowerCase() || "";
      let asset_type = fixedType || (extension === "mp4" || extension === "mov" || extension === "webm" ? "stock_footage" : "reference_image");
      const asset_source = asset_type === "stock_footage" ? "stock" : "reference";
      const body = new FormData(); body.append("file", file); body.append("asset_type", asset_type); body.append("asset_source", asset_source); body.append("notes", "Uploaded through Media Library"); if (shot.trim()) body.append("shot_id", shot.trim());
      await run(() => api(`/projects/${slug}/assets`, { method: "POST", body }), `${file.name} registered`);
    }
    resource.reload();
  };
  const selectedAsset = assets.find((item: any) => item.asset_id === selected);
  return <div className="content-wrap"><SectionTitle eyebrow={fixedType ? "Project references" : "Project media"} title={fixedType ? "Visual References" : "Media Library"} description={fixedType ? "Upload style, environment, object or character reference images." : "Browse project-owned media, inspect technical metadata and register new assets."} actions={<FilePicker accept={fixedType ? ".png,.jpg,.jpeg,.webp" : ".mp4,.mov,.webm,.png,.jpg,.jpeg,.webp"} multiple onFiles={(files) => void uploadFiles(files)} label="Upload media" />} />
    <div className="library-controls"><div className="inline-search"><Search size={15} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search filename, shot or note" /></div>{!fixedType && <SelectInput label="Type" value={type} onChange={setType} options={[["", "All media types"], ["flow_video", "Flow video"], ["reference_image", "Reference image"], ["stock_footage", "Stock footage"], ["motion_graphic", "Motion graphic"], ["thumbnail", "Thumbnail"]]} />}<TextInput label="Shot mapping" value={shot} onChange={setShot} placeholder="Optional shot-001" help="Used for non-Flow assets." /><div className="storage-usage"><b>{((resource.data?.storage_bytes || 0) / 1024 / 1024).toFixed(1)} MB</b><span>registered storage</span></div></div>
    {resource.loading ? <Loading /> : displayed.length ? <div className="media-grid">{displayed.map((asset: any) => <button className={`media-card ${selected === asset.asset_id ? "selected" : ""}`} key={asset.asset_id} onClick={() => setSelected((old) => old === asset.asset_id ? null : asset.asset_id)}><div className="media-thumb">{asset.mime_type?.startsWith("video/") ? <video src={asset.file_url} preload="metadata" muted /> : asset.mime_type?.startsWith("image/") ? <img src={asset.file_url} alt={asset.original_filename} /> : <div className="media-placeholder"><FileText size={24} /></div>}<span className="media-type">{asset.asset_type.replaceAll("_", " ")}</span></div><div className="media-card-copy"><b title={asset.original_filename}>{asset.original_filename}</b><span>{asset.shot_id || "Unmapped"} <span>·</span> {(asset.file_size / 1024 / 1024).toFixed(1)} MB</span><div><Badge tone={toneFor(asset.validation_status)}>{asset.validation_status}</Badge><Badge tone={toneFor(asset.effective_review_status)}>{asset.effective_review_status}</Badge></div></div></button>)}</div> : <EmptyState icon={<Library size={19} />} title="No assets match" detail="Upload media to create immutable project-owned copies with checksums and inspection metadata." action={<FilePicker accept={fixedType ? ".png,.jpg,.jpeg,.webp" : ".mp4,.mov,.webm,.png,.jpg,.jpeg,.webp"} multiple onFiles={(files) => void uploadFiles(files)} />} />}
    {selectedAsset && <div className="asset-detail-drawer"><div className="drawer-title"><div><div className="eyebrow">Asset details</div><h2>{selectedAsset.original_filename}</h2></div><button className="icon-button" onClick={() => setSelected(null)}><X size={17} /></button></div>{selectedAsset.mime_type?.startsWith("video/") ? <video className="drawer-media" src={selectedAsset.file_url} controls /> : selectedAsset.mime_type?.startsWith("image/") ? <img className="drawer-media" src={selectedAsset.file_url} alt={selectedAsset.original_filename} /> : null}<div className="asset-meta-grid"><div><span>Shot</span><b>{selectedAsset.shot_id || "Unmapped"}</b></div><div><span>Source</span><b>{selectedAsset.asset_source}</b></div><div><span>Checksum</span><b>{selectedAsset.sha256.slice(0, 18)}…</b></div><div><span>Registered</span><b>{formatDate(selectedAsset.registered_at)}</b></div><div><span>Duration</span><b>{formatDuration(selectedAsset.metadata?.duration)}</b></div><div><span>Video profile</span><b>{selectedAsset.metadata?.width || "—"} × {selectedAsset.metadata?.height || "—"}</b></div></div>{selectedAsset.notes && <p className="muted">{selectedAsset.notes}</p>}</div>}
    {!fixedType && <div className="subtle-callout"><ShieldCheck size={16} />Registered asset records are append-only. Use a new asset version for replacements; review events are retained in the manifest.</div>}
  </div>;
}

function AssetManagerPage({ slug, refreshKey }: PageProps) {
  const resource = useResource<any>(`/projects/${slug}/assets`, refreshKey);
  const events = resource.data?.events || [];
  return <div className="content-wrap"><SectionTitle eyebrow="Inventory" title="Asset Manager" description="Inspect append-only registration records and the effective review event for each asset." /><MediaPage {...({ slug, refreshKey } as any)} /><Panel title="Asset history" subtitle={`${events.length} registration and review events`}>{events.length ? <div className="history-list">{[...events].reverse().slice(0, 30).map((event: any, index: number) => <div className="history-row" key={`${event.asset_id}-${event.at}-${index}`}><div className={`history-dot ${event.event === "reviewed" ? "green" : ""}`} /><div><b>{event.event}{event.review_status ? ` · ${event.review_status}` : ""}</b><span>{event.asset_id}</span></div><time>{formatDate(event.at)}</time></div>)}</div> : <EmptyState title="No asset events" detail="New registrations and reviews will be recorded here." />}</Panel></div>;
}

function ReviewPage({ slug, refreshKey, run }: PageProps) {
  const assetsResource = useResource<any>(`/projects/${slug}/assets`, refreshKey);
  const flowResource = useResource<any>(`/projects/${slug}/flow`, refreshKey);
  const [selectedId, setSelectedId] = useState<string | null>(null); const [notes, setNotes] = useState("");
  const assets = (assetsResource.data?.assets || []).filter((item: any) => ["flow_video", "music", "sound_effect"].includes(item.asset_type));
  const selected = assets.find((item: any) => item.asset_id === selectedId) || assets.find((item: any) => item.effective_review_status === "unreviewed") || assets[0];
  const prompt = flowResource.data?.package?.prompts?.find((item: any) => item.shot_id === selected?.shot_id);
  const review = async (status: "approved" | "rejected") => { if (!selected) return; const result = await run(() => api(`/projects/${slug}/assets/${selected.asset_id}/review`, jsonBody({ status, notes })), `Asset ${status}`); if (result) { setSelectedId(selected.asset_id); assetsResource.reload(); flowResource.reload(); } };
  const audioAsset = selected?.mime_type?.startsWith("audio/");
  return <div className="content-wrap"><SectionTitle eyebrow="Human review" title="Review Studio" description="Preview each registered clip or audio asset, inspect its metadata, then record an explicit decision." />
    {!assets.length ? <EmptyState icon={<BadgeCheck size={20} />} title="No registered media awaiting review" detail="Import a Flow clip or upload music and sound effects before review." /> : <div className="review-layout"><Panel className="review-player-panel" title={selected?.shot_id || selected?.asset_type?.replaceAll("_", " ") || "Select an asset"} subtitle={selected?.original_filename}><div className="review-player">{selected && (audioAsset ? <audio src={selected.file_url} controls preload="metadata" /> : <video src={selected.file_url} controls preload="metadata" />)}</div><div className="review-meta"><div><span>Technical validation</span><Badge tone={toneFor(selected?.validation_status)}>{selected?.validation_status}</Badge></div><div><span>Review status</span><Badge tone={toneFor(selected?.effective_review_status)}>{selected?.effective_review_status}</Badge></div><div><span>{audioAsset ? "Audio codec" : "Resolution"}</span><b>{audioAsset ? (selected?.metadata?.streams?.find((stream: any) => stream.codec_type === "audio")?.codec_name || "—") : `${selected?.metadata?.width || "—"} × ${selected?.metadata?.height || "—"}`}</b></div><div><span>Duration</span><b>{formatDuration(selected?.metadata?.duration)}</b></div><div><span>Timeline position</span><b>{selected?.shot_id ? `Shot ${selected.shot_id.replace("shot-", "")}` : "Unmapped"}</b></div><div><span>Checksum</span><b>{selected?.sha256?.slice(0, 18)}…</b></div></div>{prompt && <div className="review-prompt"><div className="eyebrow">Prompt for this shot</div><p>{prompt.prompt_text}</p></div>}<label className="field"><span>Review notes</span><textarea rows={3} value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="What passed or needs replacement?" /></label><div className="review-actions"><Button variant="danger" onClick={() => void review("rejected")} disabled={!selected || selected.validation_status === "invalid"}>Reject asset</Button><Button variant="primary" onClick={() => void review("approved")} disabled={!selected || !["valid", "valid_with_warnings"].includes(selected.validation_status)} icon={<BadgeCheck size={15} />}>Approve asset</Button></div></Panel>
      <Panel title="Review queue" subtitle={`${assets.filter((item: any) => item.effective_review_status === "unreviewed").length} awaiting review`}><div className="review-queue">{assets.map((asset: any) => <button key={asset.asset_id} className={`review-queue-item ${selected?.asset_id === asset.asset_id ? "active" : ""}`} onClick={() => setSelectedId(asset.asset_id)}><div className="queue-thumb">{asset.mime_type?.startsWith("video/") ? <video src={asset.file_url} muted preload="metadata" /> : asset.mime_type?.startsWith("audio/") ? <AudioLines size={17} /> : <Film size={17} />}</div><div><b>{asset.shot_id || asset.asset_type.replaceAll("_", " ")}</b><span>{asset.original_filename}</span></div><Badge tone={toneFor(asset.effective_review_status)}>{asset.effective_review_status}</Badge></button>)}</div></Panel></div>}
  </div>;
}

function CaptionsPage({ slug, refreshKey, run, watchJob }: PageProps) {
  const captions = useResource<any>(`/projects/${slug}/captions`, refreshKey);
  const audio = useResource<any>(`/projects/${slug}/audio`, refreshKey);
  const styleResource = useResource<any>(`/projects/${slug}/captions/style`, refreshKey);
  const presetsResource = useResource<any>("/presets/captions", refreshKey);
  const [style, setStyle] = useState<any>(null); const [audioId, setAudioId] = useState(""); const [model, setModel] = useState("tiny"); const [language, setLanguage] = useState("en");
  const [selectedPreset, setSelectedPreset] = useState(""); const [presetName, setPresetName] = useState("");
  const [selectedTiming, setSelectedTiming] = useState(""); const [timingData, setTimingData] = useState<any>(null); const [timingLoading, setTimingLoading] = useState(false); const [wordDrafts, setWordDrafts] = useState<any[]>([]);
  const [wordPage, setWordPage] = useState(0); const wordPageSize = 50;
  const timings = captions.data?.timings || [];
  const audios = audio.data?.artifacts || [];
  const captionPresets = presetsResource.data?.presets || [];
  const editableTimings = timings.filter((item: any) => item.provider === "pycaps" && item.audio_sha256 && item.word_count > 0);
  useEffect(() => { if (styleResource.data) setStyle(styleResource.data); }, [styleResource.data]);
  useEffect(() => { if (selectedPreset && !captionPresets.some((item: any) => item.preset_id === selectedPreset)) setSelectedPreset(""); }, [captionPresets, selectedPreset]);
  useEffect(() => { const entries = audio.data?.artifacts || []; if (!audioId && entries.length) setAudioId(entries.at(-1).audio_id); }, [audio.data, audioId]);
  useEffect(() => {
    if (!editableTimings.length) { setSelectedTiming(""); return; }
    if (!editableTimings.some((item: any) => item.name === selectedTiming)) setSelectedTiming(editableTimings[0].name);
  }, [captions.data, selectedTiming]);
  useEffect(() => {
    if (!selectedTiming) { setTimingData(null); setWordDrafts([]); return; }
    let active = true;
    setTimingLoading(true);
    api<any>(`/projects/${slug}/captions/timing/${encodeURIComponent(selectedTiming)}`)
      .then((data) => { if (active) setTimingData(data); })
      .catch(() => { if (active) setTimingData(null); })
      .finally(() => { if (active) setTimingLoading(false); });
    return () => { active = false; };
  }, [slug, selectedTiming]);
  useEffect(() => { if (timingData?.words) { setWordDrafts(timingData.words.map((word: any) => ({ ...word }))); setWordPage(0); } }, [timingData]);
  useEffect(() => { setWordPage((current) => Math.min(current, Math.max(0, Math.ceil(wordDrafts.length / wordPageSize) - 1))); }, [wordDrafts.length]);
  const generate = async () => { const job = await run(() => api<Job>(`/projects/${slug}/captions/generate?audio_id=${encodeURIComponent(audioId)}&model=${encodeURIComponent(model)}&language=${encodeURIComponent(language)}`, { method: "POST" }), "PyCaps caption job queued"); if (job) watchJob(job as Job); };
  const saveStyle = async () => { const result = await run(() => api(`/projects/${slug}/captions/style`, { method: "PUT", body: JSON.stringify(style) }), "Caption style saved for Remotion renders"); if (result) styleResource.reload(); };
  const savePreset = async () => { const name = presetName.trim(); if (!name) return; const result = await run(() => api<any>("/presets/captions", jsonBody({ name, style })), "Reusable caption preset saved"); if (result) { setSelectedPreset(result.preset_id); setPresetName(result.name); presetsResource.reload(); } };
  const updatePreset = async () => { const current = captionPresets.find((item: any) => item.preset_id === selectedPreset); if (!current) return; const result = await run(() => api<any>(`/presets/captions/${encodeURIComponent(current.preset_id)}`, jsonBody({ name: current.name, style })), "Reusable caption preset updated"); if (result) presetsResource.reload(); };
  const applyPreset = async () => { const current = captionPresets.find((item: any) => item.preset_id === selectedPreset); if (!current) return; const result = await run(() => api(`/projects/${slug}/captions/style`, { method: "PUT", body: JSON.stringify(current.style) }), `Applied “${current.name}” to this project`); if (result) { setStyle(current.style); styleResource.reload(); } };
  const saveTimings = async () => { if (!timingData?.audio_id) return; const result = await run(() => api<any>(`/projects/${slug}/captions/timing/${encodeURIComponent(selectedTiming)}`, { method: "PUT", body: JSON.stringify({ audio_id: timingData.audio_id, words: wordDrafts }) }), "A new checksum-bound caption edit version was saved"); if (result) { setSelectedTiming(result.filename); captions.reload(); } };
  const updateWord = (index: number, key: string, value: any) => setWordDrafts((current) => current.map((word, i) => i === index ? { ...word, [key]: value } : word));
  const addWord = () => { const previous = wordDrafts.at(-1); const start = previous?.end_seconds ?? 0; setWordDrafts((current) => [...current, { text: "new", start_seconds: start, end_seconds: start + 0.25 }]); setWordPage(Math.floor(wordDrafts.length / wordPageSize)); };
  if (!style) return <div className="content-wrap"><Loading label="Opening caption controls" /></div>;
  const update = (key: string, value: any) => setStyle((current: any) => ({ ...current, [key]: value }));
  const pageStart = wordPage * wordPageSize;
  const pageWords = wordDrafts.slice(pageStart, pageStart + wordPageSize);
  const pageCount = Math.max(1, Math.ceil(wordDrafts.length / wordPageSize));
  return <div className="content-wrap"><SectionTitle eyebrow="Subtitles" title="Captions Studio" description="Generate word timings with PyCaps, inspect their provenance and edit only the style Remotion renders." />
    <div className="two-col caption-layout"><Panel title="Caption timing data" subtitle="Word timing and source provenance"><div className="caption-generate"><SelectInput label="Narration version" value={audioId} onChange={setAudioId} options={audios.map((item: any) => [item.audio_id, `${item.original_filename} · ${formatDuration(item.technical_metadata?.duration_seconds)}`])} /><SelectInput label="PyCaps model" value={model} onChange={setModel} options={[["tiny", "Tiny · faster"], ["base", "Base"], ["small", "Small · more accurate"]]} /><TextInput label="Language" value={language} onChange={setLanguage} /><Button variant="primary" disabled={!audioId || !audios.length} onClick={() => void generate()} icon={<Sparkles size={15} />}>Generate word timings</Button><div className="notice-box"><ShieldCheck size={15} /><span>PyCaps produces ASR timestamps. They are not forced alignment and may need review, especially for technical words.</span></div></div>
      {timings.length ? <div className="timing-list">{timings.map((item: any) => <div className="timing-row" key={item.name}><span className="file-icon"><Captions size={15} /></span><div><b>{item.name}</b><span>{item.word_count} words · {item.provider || "unknown provider"}</span></div><Badge tone={item.timestamp_provenance === "engine_verified" ? "blue" : "amber"}>{item.timestamp_provenance || "provenance missing"}</Badge><small>{item.audio_sha256?.slice(0, 12) || "not checksum-bound"}</small></div>)}</div> : <EmptyState icon={<Captions size={19} />} title="No word timings yet" detail="Generate timings for verified narration to prepare the Remotion caption track." />}
    </Panel>
    <Panel title="Subtitle appearance" subtitle="These settings are passed to the supported Remotion caption component"><div className="caption-preset-controls"><SelectInput label="Reusable caption preset" value={selectedPreset} onChange={setSelectedPreset} options={captionPresets.map((item: any) => [item.preset_id, item.name])} /><TextInput label="New preset name" value={presetName} onChange={setPresetName} /><div className="preset-actions"><Button onClick={() => void applyPreset()} disabled={!selectedPreset} icon={<Check size={14} />}>Apply to project</Button><Button onClick={() => void updatePreset()} disabled={!selectedPreset}>Update preset</Button><Button onClick={() => void savePreset()} disabled={!presetName.trim()} icon={<Plus size={14} />}>Save as new preset</Button></div></div><div className="caption-preview" style={{ fontFamily: style.fontFamily, fontSize: Math.min(style.fontSize, 32), fontWeight: style.fontWeight, color: style.color, background: style.backgroundColor, lineHeight: style.lineHeight, padding: Math.min(style.padding, 16), borderRadius: Math.min(style.borderRadius, 16) }}><span>Every second, a satellite sends a signal.</span><b style={{ color: style.highlightColor }}>Your phone measures the delay.</b></div><div className="form-row"><TextInput label="Font family" value={style.fontFamily} onChange={(value) => update("fontFamily", value)} /><SelectInput label="Position" value={style.position} onChange={(value) => update("position", value)} options={[["top", "Top"], ["center", "Center"], ["bottom", "Bottom"]]} /></div><div className="form-row three"><TextInput label="Font size" type="number" value={style.fontSize} onChange={(value) => update("fontSize", Number(value))} /><TextInput label="Font weight" type="number" value={style.fontWeight} onChange={(value) => update("fontWeight", Number(value))} /><TextInput label="Bottom / top offset" type="number" value={style.bottom} onChange={(value) => update("bottom", Number(value))} /></div><div className="form-row"><TextInput label="Text color" value={style.color} onChange={(value) => update("color", value)} /><TextInput label="Highlight color" value={style.highlightColor} onChange={(value) => update("highlightColor", value)} /><TextInput label="Background" value={style.backgroundColor} onChange={(value) => update("backgroundColor", value)} /></div><div className="form-row three"><TextInput label="Words per caption" type="number" value={style.maxWordsPerCaption} onChange={(value) => update("maxWordsPerCaption", Number(value))} /><TextInput label="Words per line" type="number" value={style.maxWordsPerLine} onChange={(value) => update("maxWordsPerLine", Number(value))} /><TextInput label="Line height" type="number" value={style.lineHeight} onChange={(value) => update("lineHeight", Number(value))} /></div><div className="panel-foot"><span>Supported: font, color, highlight, background, placement, line wrapping and padding.</span><Button variant="primary" onClick={() => void saveStyle()} icon={<Check size={15} />}>Save project style</Button></div></Panel></div>
    <Panel title="Word timing editor" subtitle="Edits are saved as new versions bound to the source narration checksum" actions={<div className="caption-edit-actions"><SelectInput label="Timing version" value={selectedTiming} onChange={setSelectedTiming} options={editableTimings.map((item: any) => [item.name, `${item.name} · ${item.word_count} words`])} /><Button onClick={addWord} disabled={!timingData} icon={<Plus size={14} />}>Add word</Button><Button variant="primary" onClick={() => void saveTimings()} disabled={!timingData?.audio_id || !wordDrafts.length || timingLoading} icon={<Check size={15} />}>Save timing version</Button></div>}>
      {timingLoading ? <Loading label="Opening word timings" /> : timingData ? <><div className="caption-provenance-row"><Badge tone="blue">{timingData.manual_edit ? "Manual review of ASR" : "ASR source"}</Badge><span>{wordDrafts.length} words · narration {timingData.audio_sha256?.slice(0, 14)}…</span><span>Source: {timingData.edited_from || timingData.filename}</span></div><div className="word-edit-pager"><Button variant="quiet" onClick={() => setWordPage((page) => Math.max(0, page - 1))} disabled={wordPage === 0}>Previous</Button><span>Words {wordDrafts.length ? `${pageStart + 1}–${Math.min(pageStart + wordPageSize, wordDrafts.length)}` : "0"} of {wordDrafts.length} · Page {wordPage + 1} / {pageCount}</span><Button variant="quiet" onClick={() => setWordPage((page) => Math.min(pageCount - 1, page + 1))} disabled={wordPage >= pageCount - 1}>Next</Button></div><div className="word-edit-table"><div className="word-edit-head"><span>WORD</span><span>START (SEC)</span><span>END (SEC)</span><span /></div>{pageWords.map((word, index) => { const wordIndex = pageStart + index; return <div className="word-edit-row" key={`${wordIndex}-${word.start_seconds}`}><input aria-label={`Word ${wordIndex + 1} text`} value={word.text} onChange={(event) => updateWord(wordIndex, "text", event.target.value)} /><input aria-label={`Word ${wordIndex + 1} start`} type="number" step="0.01" min="0" value={word.start_seconds} onChange={(event) => updateWord(wordIndex, "start_seconds", Number(event.target.value))} /><input aria-label={`Word ${wordIndex + 1} end`} type="number" step="0.01" min="0" value={word.end_seconds} onChange={(event) => updateWord(wordIndex, "end_seconds", Number(event.target.value))} /><button className="icon-button" title={`Remove word ${wordIndex + 1}`} onClick={() => setWordDrafts((current) => current.filter((_, i) => i !== wordIndex))}><X size={14} /></button></div>; })}</div></> : <EmptyState icon={<Captions size={18} />} title="No editable PyCaps timings" detail="Generate checksum-bound word timings to correct text and timestamps here." />}
    </Panel>
    <div className="subtle-callout"><CircleHelp size={16} />Subtitle alignment and ASS export remain available through the existing manual alignment service. Fully automatic forced alignment is not configured.</div>
  </div>;
}

function TimelinePage({ slug, refreshKey, run }: PageProps) {
  return <TimelineWorkspace slug={slug} refreshKey={refreshKey} run={run} title="Timeline Editor" eyebrow="Sequence" description="Reorder every planned shot and choose supported cut/fade transitions. This versioned edit is consumed by Remotion." />;
}

function EffectsPage({ slug, refreshKey, run }: PageProps) {
  return <TimelineWorkspace slug={slug} refreshKey={refreshKey} run={run} title="Effects & Transitions" eyebrow="Render-backed controls" description="Set cut or fade transitions for the active timeline. Other visual effects are not currently supported by the composition." />;
}

function TimelineWorkspace({ slug, refreshKey, run, title, eyebrow, description }: { slug: string; refreshKey: number; run: PageProps["run"]; title: string; eyebrow: string; description: string }) {
  const resource = useResource<any>(`/projects/${slug}/timeline`, refreshKey);
  const [order, setOrder] = useState<string[]>([]); const [transitions, setTransitions] = useState<Record<string, string>>({});
  useEffect(() => { if (resource.data?.shots) { setOrder(resource.data.shots.map((shot: any) => shot.shot_id)); setTransitions(Object.fromEntries(resource.data.shots.map((shot: any) => [shot.shot_id, shot.transition || "cut"]))); } }, [resource.data]);
  const move = (index: number, shift: -1 | 1) => { const next = [...order]; const target = index + shift; if (target < 0 || target >= next.length) return; [next[index], next[target]] = [next[target], next[index]]; setOrder(next); };
  const save = async () => { const result = await run(() => api(`/projects/${slug}/timeline`, { method: "PUT", body: JSON.stringify({ shot_order: order, transitions }) }), "Timeline version saved and ready for Remotion"); if (result) resource.reload(); };
  const shots = resource.data?.shots || [];
  const byId = Object.fromEntries(shots.map((shot: any) => [shot.shot_id, shot]));
  return <div className="content-wrap"><SectionTitle eyebrow={eyebrow} title={title} description={description} actions={resource.data?.editor_version && <Badge tone="blue">Edit {resource.data.editor_version}</Badge>} />
    {!resource.data?.available ? <EmptyState icon={<Film size={20} />} title="Timeline unavailable" detail={resource.data?.error || "A valid scene plan, approved clips and verified narration are required."} /> : <><div className="timeline-ruler"><div className="timeline-ruler-left"><span>{order.length} shots</span><span>{formatDuration(resource.data.actual_duration_seconds)} total</span></div><div className="timeline-track-head"><span>VIDEO · SHOT ORDER</span><span>NARRATION · LOCKED SOURCE</span></div></div><div className="timeline-rows">{order.map((shotId, index) => { const shot = byId[shotId]; return <div className="timeline-row" key={shotId}><div className="timeline-label"><span className="timeline-index">{String(index + 1).padStart(2, "0")}</span><div><b>{shotId}</b><span>{formatDuration(shot.end_seconds - shot.start_seconds)} · {shot.source?.relative_path?.split("/").at(-1) || "registered clip"}</span></div><div className="order-controls"><button className="icon-button" title="Move up" disabled={index === 0} onClick={() => move(index, -1)}><ArrowUp size={14} /></button><button className="icon-button" title="Move down" disabled={index === order.length - 1} onClick={() => move(index, 1)}><ArrowDown size={14} /></button></div></div><div className="timeline-track video-track"><div className={`clip-block ${transitions[shotId] === "fade" ? "fade" : ""}`} style={{ width: `${Math.max(22, ((shot.end_seconds - shot.start_seconds) / resource.data.actual_duration_seconds) * 100)}%` }}><span>{shotId}</span><small>{shot.scene_id}</small></div><div className="track-transition"><SelectInput label="Transition" value={transitions[shotId] || "cut"} onChange={(value) => setTransitions((current) => ({ ...current, [shotId]: value }))} options={[["cut", "Cut"], ["fade", "Fade"]]} /></div></div><div className="timeline-track narration-track"><div className="narration-block" style={{ width: `${Math.max(22, ((shot.end_seconds - shot.start_seconds) / resource.data.actual_duration_seconds) * 100)}%` }}><AudioLines size={13} /><span>{shot.narration_text?.slice(0, 66)}{shot.narration_text?.length > 66 ? "…" : ""}</span></div></div></div>; })}</div><div className="timeline-footer"><div><b>Timeline integrity</b><span>Every scene shot is present once. The narration checksum and duration remain authoritative.</span></div><Button variant="primary" onClick={() => void save()} disabled={!order.length} icon={<Check size={15} />}>Save timeline version</Button></div></>}
    <div className="subtle-callout"><CircleHelp size={16} />This editor changes shot order and cut/fade transitions. Per-clip trimming, overlays, animated graphics and arbitrary keyframes are not connected to the render composition.</div>
  </div>;
}

function RenderPage({ slug, refreshKey, project, run, watchJob }: PageProps) {
  const preflight = useResource<any>(`/projects/${slug}/render/preflight`, refreshKey);
  const existing = project?.outputs || [];
  const start = async () => { const job = await run(() => api<Job>(`/projects/${slug}/render`, { method: "POST" }), "Remotion render queued"); if (job) watchJob(job as Job); };
  return <div className="content-wrap"><SectionTitle eyebrow="Final assembly" title="Render Studio" description="Validate project readiness, render with Remotion and inspect the technical output before export." actions={<Button onClick={preflight.reload} icon={<RefreshCw size={15} />}>Refresh preflight</Button>} />
    <div className="render-top-grid"><Panel className="render-config" title="Output profile" subtitle="Current composition profile"><div className="render-profile"><div className="profile-resolution"><div className="phone-frame"><div /></div><div><b>Vertical short</b><span>1080 × 1920 · 9:16</span><span>24 FPS · MP4</span></div></div><div className="profile-codecs"><div><span>Video</span><b>H.264</b></div><div><span>Audio</span><b>AAC</b></div><div><span>Engine</span><b>Remotion</b></div></div><div className="notice-box"><CircleHelp size={15} /><span>Resolution, FPS, codec, bitrate and sample rate are fixed by the current composition. Custom render profiles are not exposed as active controls.</span></div></div></Panel>
      <Panel title="Preflight" subtitle="Live checks against current project artifacts" actions={<Badge tone={preflight.data?.ready ? "green" : "amber"}>{preflight.data?.ready ? "Ready to render" : "Needs attention"}</Badge>}>{preflight.loading ? <Loading /> : <div className="preflight-list">{(preflight.data?.checks || []).map((check: any) => <div className="preflight-row" key={check.id}><span className={`preflight-icon ${check.status}`}>{check.status === "ready" ? <Check size={14} /> : <X size={14} />}</span><div><b>{check.id.replaceAll("_", " ")}</b><span>{check.detail}</span></div><Badge tone={toneFor(check.status)}>{check.status}</Badge></div>)}</div>}</Panel></div>
    <Panel title="Render queue" subtitle="Jobs persist if you refresh or close the browser tab" actions={<Button variant="primary" onClick={() => void start()} disabled={!preflight.data?.ready} icon={<Play size={15} />}>Start render</Button>}>{preflight.data?.unsupported?.length > 0 && <div className="unsupported-row">Not available in this render profile: {preflight.data.unsupported.join(" · ")}</div>}</Panel>
    {!!existing.length && <Panel title="Output history" subtitle="Existing files are preserved and can be previewed or downloaded"><div className="output-grid">{[...existing].reverse().map((output: any) => <div className="output-card" key={output.filename}><video src={`/api/projects/${slug}/outputs/${encodeURIComponent(output.filename)}`} controls preload="metadata" /><div className="output-card-copy"><div><b>{output.filename}</b><Badge tone={output.validation?.valid ? "green" : "amber"}>{output.validation?.valid ? "validated" : "inspect"}</Badge></div><span>{formatDuration(output.validation?.duration_seconds)} · {output.validation?.video?.width || "—"} × {output.validation?.video?.height || "—"} · {(output.size_bytes / 1024 / 1024).toFixed(1)} MB</span><a className="download-link" href={`/api/projects/${slug}/outputs/${encodeURIComponent(output.filename)}`} download><Download size={14} />Download video</a></div></div>)}</div></Panel>}
    <div className="subtle-callout"><ShieldCheck size={16} />Technical validation checks streams, profile and duration. A human still needs to watch and listen for visual and audio quality.</div>
  </div>;
}

function ExportPage({ slug, project, setToast }: PageProps) {
  const outputs = project?.outputs || [];
  const backup = async () => { try { await downloadPost(`/api/projects/${slug}/backup`, `${slug}-backup.zip`); setToast({ kind: "success", text: "Project backup downloaded" }); } catch (error) { setToast({ kind: "error", text: readableError(error) }); } };
  return <div className="content-wrap"><SectionTitle eyebrow="Delivery" title="Export Studio" description="Preview and download existing outputs, or package the complete project for backup." actions={<Button variant="primary" onClick={() => void backup()} icon={<Download size={15} />}>Download project backup</Button>} />
    {outputs.length ? <div className="export-list">{[...outputs].reverse().map((output: any) => <div className="export-row" key={output.filename}><div className="export-video"><video src={`/api/projects/${slug}/outputs/${encodeURIComponent(output.filename)}`} controls preload="metadata" /></div><div className="export-info"><div className="export-title"><div><h2>{output.filename}</h2><p>{formatDate(output.modified_at)}</p></div><Badge tone={output.validation?.valid ? "green" : "amber"}>{output.validation?.valid ? "Technically validated" : "Validation unavailable"}</Badge></div><div className="export-metadata"><span>{formatDuration(output.validation?.duration_seconds)} duration</span><span>{output.validation?.video?.width || "—"} × {output.validation?.video?.height || "—"}</span><span>{(output.size_bytes / 1024 / 1024).toFixed(1)} MB</span><span>{output.validation?.audio?.codec || "Audio metadata unavailable"}</span></div><div className="export-actions"><a className="button primary" href={`/api/projects/${slug}/outputs/${encodeURIComponent(output.filename)}`} download><Download size={15} />Download MP4</a><Button onClick={() => void backup()} icon={<FolderOpen size={15} />}>Backup project</Button></div></div></div>)}</div> : <EmptyState icon={<Film size={19} />} title="No final output yet" detail="Run render preflight when the approved clips, narration and captions are ready." action={<Button variant="primary" onClick={() => { window.location.hash = `/${slug}/render`; }}>Open Render Studio</Button>} />}
    <Panel title="Publishing metadata" subtitle="This project currently exports media files only"><div className="metadata-placeholder"><div><b>Platform descriptions</b><span>Titles, descriptions, hashtags and chapters are not generated by the current engine.</span></div><Badge>Manual</Badge><div><b>Publishing integration</b><span>No social platform account is connected. Publishing is not available.</span></div><Badge>Not connected</Badge></div></Panel>
  </div>;
}

function TemplatesPage({ slug, navigate, run, refreshKey }: PageProps) {
  const presetsResource = useResource<any>("/presets/captions", refreshKey);
  const captionPresets = presetsResource.data?.presets || [];
  const [showCreate, setShowCreate] = useState(false);
  const create = async (name: string, newSlug: string, topic: string) => { const result = await run(async () => { const created = await api<{ slug: string }>("/projects", jsonBody({ slug: newSlug, name, template: "vertical_explainer" })); await api(`/projects/${newSlug}/scripts/editor-buffer`, { method: "PUT", body: JSON.stringify({ title: name, topic: topic || name, narration_text: "", language: "en", audience: "general audience", tone: "clear", hook: "" }) }); return created; }, "Project created from template"); if (result) navigate(`${result.slug}/research`); };
  const duplicate = async () => { if (!slug) return; const next = window.prompt("New project slug", `${slug}-template`); if (!next) return; const result = await run(() => api(`/projects/${slug}/duplicate`, jsonBody({ slug: next, name: "New production", include_original_script: false })), "Project setup copied"); if (result) navigate(`${next}/overview`); };
  return <div className="content-wrap"><SectionTitle eyebrow="Reusable setup" title="Templates & Presets" description="Start a project with the supported vertical explainer defaults or copy a clean project setup." /><div className="template-grid"><div className="template-card featured"><div className="template-preview"><div className="template-phone"><span>9:16</span><Film size={28} /></div><div className="template-preview-copy"><span>AI VIDEO STUDIO</span><b>One clear story.<br />One vertical frame.</b><small>Short explainer</small></div></div><div className="template-card-copy"><div><Badge tone="blue">Project template</Badge><h2>Vertical explainer</h2><p>1080 × 1920 at 24 FPS, with an empty script buffer and the existing project structure.</p></div><Button variant="primary" onClick={() => setShowCreate(true)} icon={<Plus size={15} />}>Use template</Button></div></div><div className="template-card preset-card"><div className="preset-preview"><Captions size={28} /><span>Reusable caption styles</span></div><div className="template-card-copy"><div><Badge>Caption presets</Badge><h2>{captionPresets.length ? `${captionPresets.length} saved` : "No saved presets"}</h2><p>Caption presets are stored outside individual projects and can be applied or updated from Captions Studio.</p></div><Button onClick={() => slug && navigate(`${slug}/captions`)} disabled={!slug}>Open caption studio</Button></div></div></div><Panel title="Saved caption presets" subtitle="Reusable Remotion styles available to every project">{presetsResource.loading ? <Loading /> : captionPresets.length ? <div className="timing-list">{captionPresets.map((preset: any) => <div className="timing-row" key={preset.preset_id}><span className="file-icon"><Captions size={15} /></span><div><b>{preset.name}</b><span>{preset.style?.fontFamily || "Caption style"} · {preset.style?.maxWordsPerCaption || 0} words per caption</span></div><Badge tone="blue">Updated {formatDate(preset.updated_at)}</Badge><Button onClick={() => slug && navigate(`${slug}/captions`)} disabled={!slug}>Edit or apply</Button></div>)}</div> : <EmptyState icon={<Captions size={19} />} title="No reusable caption styles yet" detail="In Captions Studio, save the current supported style as a named preset." />}</Panel>{slug && <Panel title="Copy current setup" subtitle="Creates a new project ID and copies settings plus an optional original script. Approved artifacts and assets are not cloned because their checksums bind to the original project." actions={<Button onClick={() => void duplicate()} icon={<Plus size={15} />}>Duplicate setup</Button>}><div className="notice-box"><ShieldCheck size={15} /><span>This creates a clean project, not a second editable copy of the approved production history.</span></div></Panel>}{showCreate && <CreateProjectModal onClose={() => setShowCreate(false)} onCreate={create} />}</div>;
}

function JobsPage({ slug, jobs, refreshKey, refresh, watchJob, run }: PageProps) {
  const resource = useResource<Job[]>(`/jobs${slug ? `?project=${encodeURIComponent(slug)}&limit=100` : "?limit=100"}`, refreshKey);
  const list = resource.data || jobs;
  const cancel = async (job: Job) => { await run(() => api(`/jobs/${job.job_id}/cancel`, { method: "POST" }), "Queued job cancelled"); refresh(); };
  return <div className="content-wrap"><SectionTitle eyebrow="Background operations" title="Job Manager" description="Job status and errors are persisted locally and remain available after a browser refresh." actions={<Button onClick={() => resource.reload()} icon={<RefreshCw size={15} />}>Refresh</Button>} /><div className="job-summary-row"><div><span>Active</span><b>{list.filter((job) => ["queued", "running"].includes(job.status)).length}</b></div><div><span>Completed</span><b>{list.filter((job) => job.status === "complete").length}</b></div><div><span>Needs attention</span><b>{list.filter((job) => ["failed", "interrupted"].includes(job.status)).length}</b></div></div>
    {list.length ? <div className="job-list">{list.map((job) => <JobCard key={job.job_id} job={job} watchJob={watchJob} onCancel={() => void cancel(job)} />)}</div> : <EmptyState icon={<Activity size={19} />} title="No jobs yet" detail="Voice generation, captions and renders will appear here once started." />}</div>;
}

function JobCard({ job, watchJob, onCancel }: { job: Job; watchJob: (job: Job) => void; onCancel: () => void }) {
  return <article className="job-card"><div className={`job-card-icon ${toneFor(job.status)}`}><Activity size={17} /></div><div className="job-main"><div className="job-title-line"><b>{job.kind.replaceAll(".", " ")}</b><Badge tone={toneFor(job.status)}>{job.status}</Badge></div><span>{job.project_slug} <span>·</span> {job.message}</span><div className="progress-track"><div style={{ width: `${job.progress || 0}%` }} /></div><small>{job.job_id} <span>·</span> updated {formatDate(job.updated_at)}</small>{job.error && <div className="job-error">{job.error}</div>}</div><div className="job-actions">{["queued", "running"].includes(job.status) && <Button onClick={() => watchJob(job)} icon={<RefreshCw size={14} />}>Follow</Button>}{job.status === "queued" && <Button variant="danger" onClick={onCancel}>Cancel</Button>}</div></article>;
}

function ProjectSettingsPage({ slug, refreshKey, project, run, refresh }: PageProps) {
  const resource = useResource<any>(`/projects/${slug}/settings`, refreshKey);
  const [language, setLanguage] = useState("en"); const [platforms, setPlatforms] = useState("");
  useEffect(() => { if (resource.data?.manifest) { setLanguage(resource.data.manifest.language || "en"); setPlatforms((resource.data.manifest.platform_targets || []).join(", ")); } }, [resource.data]);
  const save = async () => { const targets = platforms.split(",").map((item) => item.trim()).filter(Boolean); const result = await run(() => api(`/projects/${slug}/configuration`, { method: "PATCH", body: JSON.stringify({ language, platform_targets: targets }) }), "Project defaults saved"); if (result) refresh(); };
  const settings = resource.data;
  return <div className="content-wrap"><SectionTitle eyebrow="Project configuration" title="Settings" description="Change project metadata and inspect the local providers available to this workspace." />
    <div className="two-col"><Panel title="Project defaults" subtitle="These values are stored in the existing project manifest"><TextInput label="Language code" value={language} onChange={setLanguage} /><TextInput label="Target platforms" value={platforms} onChange={setPlatforms} placeholder="youtube_shorts, instagram_reels" help="Separate targets with commas." /><div className="fixed-settings"><div><span>Aspect ratio</span><b>{project?.manifest?.aspect_ratio || "9:16"}</b></div><div><span>Resolution</span><b>{project?.manifest?.resolution?.width || 1080} × {project?.manifest?.resolution?.height || 1920}</b></div><div><span>Frame rate</span><b>{project?.manifest?.fps || 24} FPS</b></div><div><span>Output</span><b>MP4 · H.264 / AAC</b></div></div><Button variant="primary" onClick={() => void save()} icon={<Check size={15} />}>Save project defaults</Button></Panel>
      <Panel title="Provider status" subtitle="Secrets remain backend-side and are never returned to the browser"><ProviderRow name="VoiceStudio" detail="Narration synthesis" state={settings?.voice_provider} /><ProviderRow name="PyCaps" detail="Word transcription" state={settings?.pycaps} /><ProviderRow name="Remotion" detail="Composition rendering" state={settings?.remotion} /><ProviderRow name="Google Flow" detail="Manual browser workflow" state={settings?.flow} manual /></Panel></div>
    <Panel title="Workspace paths" subtitle="Local environment"><div className="path-card"><span>Project root</span><code>{settings?.workspace_root || "Loading…"}</code></div><div className="path-card"><span>Project UUID</span><code>{settings?.manifest?.project_id || "—"}</code></div><div className="notice-box"><ShieldCheck size={15} /><span>Remote provider credentials are configured through environment variables. They are not saved in project files or shown in the browser.</span></div></Panel>
  </div>;
}

function ProviderRow({ name, detail, state, manual = false }: { name: string; detail: string; state?: any; manual?: boolean }) {
  const available = Boolean(state?.available);
  return <div className="provider-row"><div className="provider-mini"><div className={`provider-light ${available ? "green" : manual ? "amber" : "gray"}`} /><div><b>{name}</b><span>{detail}</span></div></div><Badge tone={available ? "green" : manual ? "amber" : "neutral"}>{manual ? "Manual" : available ? "Available" : "Not detected"}</Badge></div>;
}

function GlobalSettingsPage({ refreshKey }: PageProps) {
  const resource = useResource<any>("/health", refreshKey);
  const status = resource.data;
  return <div className="content-wrap"><SectionTitle eyebrow="Application" title="Settings" description="Local workspace status and diagnostics." /><div className="two-col"><Panel title="Application status" subtitle="This instance runs on the current device"><div className="settings-status"><div><span>Application</span><Badge tone="green">{status?.status || "checking"}</Badge></div><div><span>Workspace root</span><code>{status?.workspace_root || "—"}</code></div><div><span>Binding</span><b>Loopback only · 127.0.0.1</b></div><div><span>API docs</span><a href="/docs" target="_blank" rel="noreferrer">Open FastAPI documentation <ExternalLink size={13} /></a></div></div></Panel><Panel title="Connected capabilities" subtitle="Availability is detected locally"><ProviderRow name="VoiceStudio" detail="Local narration service" state={status?.providers?.voicestudio} /><ProviderRow name="PyCaps" detail="Caption timing adapter" state={status?.providers?.pycaps} /><ProviderRow name="Remotion" detail="Browser composition renderer" state={status?.providers?.remotion} /><ProviderRow name="Google Flow" detail="Manual web generation" manual /></Panel></div><div className="subtle-callout"><ShieldCheck size={16} />This development workspace has no user accounts. Keep the server bound to loopback; do not expose it to a network.</div></div>;
}
