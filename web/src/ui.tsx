import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { FolderOpen, LoaderCircle, Upload } from "lucide-react";
import { api, readableError } from "./api";

export type Toast = { kind: "success" | "error" | "info"; text: string };
export type Project = { slug: string; name: string; status?: string; production_status?: string; current_stage?: string; output_count?: number; latest_output?: string; modified_at?: string; workflow_status?: any; error?: string };
export type Job = { job_id: string; project_slug: string; kind: string; status: string; progress?: number; message?: string; error?: string; updated_at: string; result?: any };
type LoadedResource<T> = { url: string; value: T };
type FailedResource = { url: string; message: string };
export type PageProps = {
  section: string; slug: string; project: any; projects: Project[]; jobs: Job[]; refreshKey: number;
  busy: boolean; navigate: (path: string) => void; refresh: () => void;
  run: <T>(operation: () => Promise<T>, success?: string) => Promise<T | undefined>;
  watchJob: (job: Job) => void; setToast: (toast: Toast | null) => void;
};
export type Resource<T> = { data: T | null; loading: boolean; error: string | null; reload: () => void };
export type ScriptBuffer = { title: string; topic: string; narration_text: string; language: string; audience: string; tone: string; hook: string; updated_at?: string | null };

export function useResource<T>(url: string | null, refreshKey: number): Resource<T> {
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

export function SectionTitle({ eyebrow, title, description, actions }: { eyebrow?: string; title: ReactNode; description?: string; actions?: ReactNode }) {
  return <div className="section-title-row"><div>{eyebrow && <div className="eyebrow">{eyebrow}</div>}<h1>{title}</h1>{description && <p>{description}</p>}</div>{actions && <div className="section-title-actions">{actions}</div>}</div>;
}

export function Panel({ title, subtitle, actions, children, className = "" }: { title?: string; subtitle?: string; actions?: ReactNode; children: ReactNode; className?: string }) {
  return <section className={`panel ${className}`}><div className="panel-head">{(title || subtitle) && <div>{title && <h2>{title}</h2>}{subtitle && <p>{subtitle}</p>}</div>}{actions && <div className="panel-actions">{actions}</div>}</div>{children}</section>;
}

export function Button({ children, variant = "secondary", icon, disabled, onClick, type = "button", title }: { children: ReactNode; variant?: "primary" | "secondary" | "quiet" | "danger"; icon?: ReactNode; disabled?: boolean; onClick?: () => void; type?: "button" | "submit"; title?: string }) {
  return <button type={type} title={title} disabled={disabled} onClick={onClick} className={`button ${variant}`}>{icon}{children}</button>;
}

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: "green" | "blue" | "amber" | "red" | "neutral" }) {
  return <span className={`badge ${tone}`}><span className="badge-dot" />{children}</span>;
}

export function EmptyState({ icon, title, detail, action }: { icon?: ReactNode; title: string; detail: string; action?: ReactNode }) {
  return <div className="empty-state"><div className="empty-icon">{icon || <FolderOpen size={16} strokeWidth={1.5} />}</div><h3>{title}</h3><p>{detail}</p>{action && <div>{action}</div>}</div>;
}

export function Loading({ label = "Loading workspace" }: { label?: string }) {
  return <div className="loading-row"><LoaderCircle size={16} strokeWidth={1.5} className="spin" />{label}</div>;
}

export function TextInput({ label, value, onChange, placeholder, type = "text", help }: { label: string; value: string | number; onChange: (value: string) => void; placeholder?: string; type?: string; help?: string }) {
  return <label className="field"><span>{label}</span><input type={type} value={value} placeholder={placeholder} onChange={(event) => onChange(event.target.value)} />{help && <small>{help}</small>}</label>;
}

export function SelectInput({ label, value, onChange, options }: { label: string; value: string; onChange: (value: string) => void; options: Array<[string, string]> }) {
  return <label className="field"><span>{label}</span><div className="select-wrap"><select value={value} onChange={(event) => onChange(event.target.value)}>{options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}</select></div></label>;
}

export function FilePicker({ accept, multiple, onFiles, label = "Choose file" }: { accept: string; multiple?: boolean; onFiles: (files: FileList) => void; label?: string }) {
  return <label className="button secondary file-picker"><Upload size={16} strokeWidth={1.5} />{label}<input type="file" accept={accept} multiple={multiple} onChange={(event) => event.target.files?.length && onFiles(event.target.files)} /></label>;
}

export function pluralize(count: number, singular: string, plural = `${singular}s`): string {
  return `${count} ${count === 1 ? singular : plural}`;
}

export function formatDate(value?: string) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export function formatDuration(seconds?: number) {
  if (!seconds || !Number.isFinite(seconds)) return "—";
  const whole = Math.round(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

export function toneFor(status?: string): "green" | "blue" | "amber" | "red" | "neutral" {
  if (["complete", "approved", "valid", "ready"].includes(status || "")) return "green";
  if (["running", "rendering", "reviewing", "downloaded"].includes(status || "")) return "blue";
  if (["blocked", "failed", "rejected", "invalid"].includes(status || "")) return "red";
  if (["pending", "queued", "unreviewed", "planned"].includes(status || "")) return "amber";
  return "neutral";
}
