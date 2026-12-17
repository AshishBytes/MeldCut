import { useState } from "react";
import { Film, Plus } from "lucide-react";
import { api } from "../api";
import { Badge, Button, EmptyState, Panel, SectionTitle, SelectInput, TextInput, useResource } from "../ui";
import type { PageProps } from "../ui";

export function AIEditorPage({ refreshKey, run, refresh }: PageProps) {
  const sessionsRes = useResource<any>("/editor/sessions", refreshKey);
  const channelsRes = useResource<any>("/channels", refreshKey);
  const [title, setTitle] = useState("");
  const [channelId, setChannelId] = useState("default");
  const [rules, setRules] = useState("");
  const [criticScore, setCriticScore] = useState("9.8");
  const [criticNotes, setCriticNotes] = useState("");

  const sessions: any[] = sessionsRes.data?.sessions || [];
  const channels: any[] = channelsRes.data?.channels || [];

  const createSession = async () => {
    if (!title.trim()) return;
    const res = await run(
      () => api<any>("/editor/sessions", { method: "POST", body: JSON.stringify({ title: title.trim(), channel_id: channelId, style_rules: rules }) }),
      "AI Editor workspace created with STYLE_RULES.md & references/NOTES.txt",
    );
    if (res) { setTitle(""); setRules(""); refresh(); }
  };

  return (
    <div className="content-wrap">
      <SectionTitle
        eyebrow="Long-form & Reels"
        title="Reference-driven Edit Studio"
        description="Create workspaces with raw_footage/, references/NOTES.txt, B-rolls/, and STYLE_RULES.md; enforce the >= 9.7/10 critic gate before human sign-off."
      />
      <div className="two-col">
        <Panel title="New edit session" subtitle="Generates workspace folders, STYLE_RULES.md, and initial storyboard">
          <TextInput label="Video title" value={title} onChange={setTitle} placeholder="GTA 6 Breakdown Episode 1" />
          <SelectInput
            label="Channel style profile"
            value={channelId}
            onChange={setChannelId}
            options={(channels.length ? channels : [{ channel_id: "default", name: "Default Channel" }]).map((ch: any) => [ch.channel_id, ch.name])}
          />
          <TextInput label="Style rules (optional)" value={rules} onChange={setRules} placeholder="Colors, fonts, pacing, never cover face..." />
          <Button variant="primary" onClick={() => void createSession()} icon={<Plus size={16} strokeWidth={1.5} />}>Create edit session</Button>
        </Panel>
        <Panel title="Critic review defaults" subtitle="Applied when clicking Run critic on a session below (requires >= 9.7/10 and 0 blockers)">
          <TextInput label="Critic score (0-10)" value={criticScore} onChange={setCriticScore} />
          <TextInput label="Critic notes" value={criticNotes} onChange={setCriticNotes} placeholder="Audio -14 LUFS, captions safe, zero blockers" />
        </Panel>
      </div>
      <Panel title="Edit sessions" subtitle="Approve storyboard -> record critic (>= 9.7) -> final human approval">
        {sessions.length === 0 ? (
          <EmptyState icon={<Film size={16} strokeWidth={1.5} />} title="No edit sessions yet" detail="Create a session above to generate a reference-driven edit workspace." />
        ) : (
          <div className="job-list">
            {sessions.map((s) => (
              <article key={s.session_id} className="job-card">
                <div className="job-main">
                  <div className="job-title-line"><b>{s.title}</b><Badge tone={s.status === "human_approved" ? "green" : s.status === "critic_passed" ? "blue" : "amber"}>{s.status}</Badge></div>
                  <span>{s.channel_id} · {s.session_id}</span>
                  <small>Workspace: {s.raw_footage_dir}</small>
                </div>
                <div className="job-actions">
                  {s.status === "draft_plan" && <Button onClick={() => void run(() => api(`/editor/sessions/${s.session_id}/approve-plan`, { method: "POST" }), "Storyboard approved").then(() => refresh())}>Approve plan</Button>}
                  {s.status !== "human_approved" && <Button onClick={() => void run(() => api(`/editor/sessions/${s.session_id}/critic`, { method: "POST", body: JSON.stringify({ score: Number(criticScore) || 9.8, blockers: [], notes: criticNotes }) }), "Critic review recorded").then(() => refresh())}>Run critic</Button>}
                  {s.status === "critic_passed" && <Button variant="primary" onClick={() => void run(() => api(`/editor/sessions/${s.session_id}/approve-final`, { method: "POST" }), "Final edit approved").then(() => refresh())}>Final approve</Button>}
                </div>
              </article>
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}
