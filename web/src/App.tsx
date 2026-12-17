import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AudioLines, AudioWaveform, BadgeCheck, Boxes, Captions,
  Clapperboard, Command, Download, FileAudio, FolderKanban, Gauge, Globe, Image,
  LayoutDashboard, Library, ListTodo, Menu, MonitorCog, NotebookPen, Palette,
  PanelsTopLeft, Scissors, Search, Settings2, Sparkles, WandSparkles, X,
} from "lucide-react";
import { api, readableError } from "./api";
import { BrandSymbol } from "./components/Brand";
import { PageRouter } from "./pages";

type Project = {
  slug: string; name: string; project_id?: string; status?: string;
  current_stage?: string; output_count?: number; latest_output?: string; error?: string;
};
type Job = { job_id: string; project_slug: string; kind: string; status: string; message?: string; progress?: number; error?: string; updated_at: string };
type Toast = { kind: "success" | "error" | "info"; text: string };

const nav = [
  { id: "research", title: "Research Studio", icon: NotebookPen, group: "Create" },
  { id: "script", title: "Script Studio", icon: FileAudio, group: "Create" },
  { id: "voice", title: "Voice Studio", icon: AudioLines, group: "Create" },
  { id: "scenes", title: "Scene Planner", icon: PanelsTopLeft, group: "Create" },
  { id: "references", title: "Visual References", icon: Image, group: "Create" },
  { id: "flow", title: "Flow Prompts", icon: WandSparkles, group: "Create" },
  { id: "media", title: "Media Library", icon: Library, group: "Assets" },
  { id: "assets", title: "Asset Manager", icon: Boxes, group: "Assets" },
  { id: "review", title: "Review Studio", icon: BadgeCheck, group: "Assets" },
  { id: "captions", title: "Captions Studio", icon: Captions, group: "Edit" },
  { id: "timeline", title: "Timeline Editor", icon: AudioWaveform, group: "Edit" },
  { id: "audio", title: "Audio Studio", icon: FileAudio, group: "Edit" },
  { id: "effects", title: "Effects & Transitions", icon: Palette, group: "Edit" },
  { id: "render", title: "Render Studio", icon: Clapperboard, group: "Deliver" },
  { id: "export", title: "Export Studio", icon: Download, group: "Deliver" },
  { id: "templates", title: "Templates & Presets", icon: Sparkles, group: "Deliver" },
  { id: "jobs", title: "Job Manager", icon: ListTodo, group: "System" },
  { id: "settings", title: "Settings", icon: Settings2, group: "System" },
];

const pageTitles: Record<string, string> = {
  overview: "Project overview", dashboard: "Home", projects: "Projects", clipper: "AI Clipper",
  "ai-editor": "AI Editor", distribute: "Distribute", "channels-ai": "Channels & AI",
  ...Object.fromEntries(nav.map((item) => [item.id, item.title])),
};

function parseRoute(): string[] {
  const raw = window.location.hash.replace(/^#\/?/, "").split("?", 1)[0];
  return raw ? raw.split("/").filter(Boolean) : ["dashboard"];
}

export function App() {
  const [route, setRoute] = useState(parseRoute);
  const [projects, setProjects] = useState<Project[]>([]);
  const [project, setProject] = useState<Record<string, any> | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<Toast | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    const saved = localStorage.getItem("meldcut-theme") ?? localStorage.getItem("studio-theme");
    return saved === "light" ? "light" : "dark";
  });

  useEffect(() => {
    const onHash = () => setRoute(parseRoute());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const activeSlug = route.length > 1 && !["dashboard", "projects", "clipper", "ai-editor", "distribute", "channels-ai", "jobs", "settings"].includes(route[0]) ? route[0] : "";
  const section = activeSlug ? route[1] || "overview" : route[0];
  const currentProject = projects.find((item) => item.slug === activeSlug);
  const title = pageTitles[section] || "MeldCut";

  const navigate = useCallback((destination: string) => {
    window.location.hash = `/${destination}`;
    setSidebarOpen(false);
    window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
    document.querySelector(".page-scroll")?.scrollTo(0, 0);
  }, []);

  const refresh = useCallback(() => setRefreshKey((value) => value + 1), []);

  const loadProjects = useCallback(async () => {
    try {
      setProjects(await api<Project[]>("/projects"));
    } catch (error) {
      setToast({ kind: "error", text: readableError(error) });
    }
  }, []);

  useEffect(() => { void loadProjects(); }, [loadProjects, refreshKey]);
  useEffect(() => {
    if (!activeSlug) { setProject(null); return; }
    let mounted = true;
    api<Record<string, any>>(`/projects/${encodeURIComponent(activeSlug)}`)
      .then((data) => { if (mounted) setProject(data); })
      .catch((error) => { if (mounted) setToast({ kind: "error", text: readableError(error) }); });
    return () => { mounted = false; };
  }, [activeSlug, refreshKey]);

  useEffect(() => {
    let mounted = true;
    const load = async () => {
      try {
        const query = activeSlug ? `?project=${encodeURIComponent(activeSlug)}&limit=12` : "?limit=12";
        const data = await api<Job[]>(`/jobs${query}`);
        if (mounted) setJobs(data);
      } catch {
        // The API health indicator and page-level error surface cover connection failures.
      }
    };
    void load();
    const interval = window.setInterval(() => { void load(); }, 4000);
    return () => { mounted = false; window.clearInterval(interval); };
  }, [activeSlug, refreshKey]);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), toast.kind === "error" ? 7000 : 3600);
    return () => window.clearTimeout(timer);
  }, [toast]);
  useEffect(() => { document.title = `${title} · MeldCut`; }, [title]);
  useEffect(() => { localStorage.setItem("meldcut-theme", theme); }, [theme]);

  const run = useCallback(async <T,>(operation: () => Promise<T>, success?: string): Promise<T | undefined> => {
    setBusy(true);
    try {
      const result = await operation();
      if (success) setToast({ kind: "success", text: success });
      refresh();
      return result;
    } catch (error) {
      setToast({ kind: "error", text: readableError(error) });
      return undefined;
    } finally {
      setBusy(false);
    }
  }, [refresh]);

  const watchJob = useCallback((job: Job) => {
    setToast({ kind: "info", text: `${job.kind.replaceAll(".", " ")} queued` });
    const stream = new EventSource(`/api/jobs/${job.job_id}/events`);
    stream.onmessage = (event) => {
      try {
        const update = JSON.parse(event.data) as Job;
        setJobs((items) => [update, ...items.filter((item) => item.job_id !== update.job_id)]);
        if (["complete", "failed", "interrupted"].includes(update.status)) {
          stream.close();
          setToast(update.status === "complete"
            ? { kind: "success", text: `${update.kind.replaceAll(".", " ")} complete` }
            : { kind: "error", text: update.error || `${update.kind.replaceAll(".", " ")} failed` });
          refresh();
        }
      } catch {
        stream.close();
      }
    };
    stream.onerror = () => stream.close();
  }, [refresh]);

  const groups = useMemo(() => [...new Set(nav.map((item) => item.group))], []);

  return (
    <div className={`app-shell ${theme}`}>
      {sidebarOpen && <button className="mobile-scrim" aria-label="Close menu" onClick={() => setSidebarOpen(false)} />}
      <aside className={`sidebar ${sidebarOpen ? "open" : ""}`}>
        <div className="brand-row">
          <div className="brand-mark"><BrandSymbol size={18} /></div>
          <div className="brand-name">Meld<span>Cut</span></div>
          <button className="icon-button collapse-button" title="Close navigation" onClick={() => setSidebarOpen(false)}><X size={17} /></button>
        </div>
        <button className={`nav-item primary-nav ${section === "dashboard" ? "active" : ""}`} onClick={() => navigate("dashboard")}>
          <LayoutDashboard size={17} /><span>Home</span><span className="nav-shortcut">⌘1</span>
        </button>
        <button className={`nav-item primary-nav ${section === "clipper" ? "active" : ""}`} onClick={() => navigate("clipper")}>
          <Scissors size={17} /><span>AI Clipper</span>
        </button>
        <button className={`nav-item primary-nav ${section === "ai-editor" ? "active" : ""}`} onClick={() => navigate("ai-editor")}>
          <WandSparkles size={17} /><span>AI Editor</span>
        </button>
        <button className={`nav-item primary-nav ${section === "distribute" ? "active" : ""}`} onClick={() => navigate("distribute")}>
          <Globe size={17} /><span>Distribute</span>
        </button>
        <button className={`nav-item primary-nav ${section === "channels-ai" ? "active" : ""}`} onClick={() => navigate("channels-ai")}>
          <Settings2 size={17} /><span>Channels & AI</span>
        </button>
        <button className={`nav-item primary-nav ${section === "projects" ? "active" : ""}`} onClick={() => navigate("projects")}>
          <FolderKanban size={17} /><span>Studio Projects</span><span className="nav-count">{projects.length}</span>
        </button>
        <div className="sidebar-projects">
          <div className="section-label">STUDIO PROJECT</div>
          <div className="project-select-wrap">
            <select value={activeSlug} aria-label="Select current project" onChange={(event) => event.target.value ? navigate(`${event.target.value}/overview`) : navigate("dashboard")}>
              <option value="">None (Clipper / Quick mode)</option>
              {projects.map((item) => <option key={item.slug} value={item.slug}>{item.name}</option>)}
            </select>
          </div>
          {currentProject && <div className="project-current"><span className={`status-dot ${currentProject.status === "complete" ? "green" : "blue"}`} />{currentProject.name}</div>}
        </div>
        {activeSlug ? groups.map((group) => (
          <div className="nav-group" key={group}>
            <div className="section-label">{group.toUpperCase()}</div>
            {nav.filter((item) => item.group === group).map((item) => {
              const Icon = item.icon;
              return <button key={item.id} className={`nav-item ${section === item.id ? "active" : ""}`} onClick={() => navigate(`${activeSlug}/${item.id}`)}>
                <Icon size={16} /><span>{item.title}</span>{item.id === "jobs" && jobs.some((job) => ["queued", "running"].includes(job.status)) && <span className="live-dot" />}
              </button>;
            })}
          </div>
        )) : (
          <div className="nav-group">
            <div className="section-label">SYSTEM</div>
            <button className={`nav-item ${section === "jobs" ? "active" : ""}`} onClick={() => navigate("jobs")}><ListTodo size={16} /><span>Job Manager</span></button>
            <button className={`nav-item ${section === "settings" ? "active" : ""}`} onClick={() => navigate("settings")}><MonitorCog size={16} /><span>Settings</span></button>
          </div>
        )}
        <div className="sidebar-footer">
          <div className="local-status"><span className="status-dot green" />Local workspace <span className="local-only">LOCAL</span></div>
          <div className="user-row"><div className="user-avatar">MC</div><div><b>MeldCut workspace</b><small>Private on this device</small></div><button className="icon-button" title="Settings" onClick={() => navigate(activeSlug ? `${activeSlug}/settings` : "settings")}><MonitorCog size={16} /></button></div>
        </div>
      </aside>

      <main className="main-shell">
        <header className="topbar">
          <div className="topbar-left">
            <button className="icon-button menu-button" title="Open navigation" onClick={() => setSidebarOpen(true)}><Menu size={19} /></button>
            <div className="breadcrumbs"><span>MeldCut</span><span className="crumb-sep">/</span>{activeSlug && <><button onClick={() => navigate("projects")}>Projects</button><span className="crumb-sep">/</span><button onClick={() => navigate(`${activeSlug}/overview`)}>{currentProject?.name || activeSlug}</button><span className="crumb-sep">/</span></>}<b>{title}</b></div>
          </div>
          <div className="topbar-actions">
            <button className="search-button" onClick={() => navigate("projects")}><Search size={15} /><span>Search projects</span><kbd>⌘ K</kbd></button>
            <div className="topbar-divider" />
            <button className="icon-button theme-button" title="Toggle color theme" onClick={() => setTheme((old) => old === "dark" ? "light" : "dark")}><Gauge size={17} /></button>
            <button className="help-button" title="Open API status" onClick={() => window.open("/docs", "_blank", "noopener,noreferrer")}><Command size={16} /></button>
          </div>
        </header>

        {busy && <div className="global-progress" />}
        <div className="page-scroll">
          <PageRouter
            section={section}
            slug={activeSlug}
            project={project}
            projects={projects}
            jobs={jobs}
            refreshKey={refreshKey}
            busy={busy}
            navigate={navigate}
            refresh={refresh}
            run={run}
            watchJob={watchJob}
            setToast={setToast}
          />
        </div>
        <footer className="app-footer">
          <span><span className="status-dot green" />All project files stay in your workspace</span>
          <span>MeldCut 0.2 <span className="footer-sep">·</span> Local mode</span>
        </footer>
        <nav className="studio-dock" aria-label="Quick workflow dock">
          {[
            { id: "dashboard", label: "Home", icon: LayoutDashboard },
            { id: "clipper", label: "Clipper", icon: Scissors },
            { id: "ai-editor", label: "AI Editor", icon: WandSparkles },
            { id: "distribute", label: "Distribute", icon: Globe },
            { id: "channels-ai", label: "Channels & AI", icon: Settings2 },
          ].map((item) => {
            const Icon = item.icon;
            const active = !activeSlug && section === item.id;
            return (
              <button key={item.id} type="button" className={`dock-item ${active ? "active" : ""}`} onClick={() => navigate(item.id)}>
                <Icon size={14} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </main>
      {toast && <div className={`toast ${toast.kind}`} role="status"><span className="toast-icon">{toast.kind === "success" ? "✓" : toast.kind === "error" ? "!" : "↻"}</span><span>{toast.text}</span><button onClick={() => setToast(null)} aria-label="Dismiss"><X size={15} /></button></div>}
    </div>
  );
}
