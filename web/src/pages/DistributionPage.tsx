import { useEffect, useState } from "react";
import { Check, Download, Sparkles } from "lucide-react";
import { api } from "../api";
import { GradientText, StarBorderButton } from "../components/MotionPrimitives";
import { Badge, Button, EmptyState, Panel, SectionTitle, SelectInput, TextInput, useResource } from "../ui";
import type { PageProps } from "../ui";

export function DistributionPage({ refreshKey, run, refresh }: PageProps) {
  const readyRes = useResource<any>("/publish/readiness", refreshKey);
  const sourcesRes = useResource<any>("/publish/sources", refreshKey);
  const jobsRes = useResource<any>("/publish/jobs", refreshKey);
  const channelsRes = useResource<any>("/channels", refreshKey);

  const [mediaPath, setMediaPath] = useState("");
  const [title, setTitle] = useState("");
  const [score, setScore] = useState("8");
  const [selectedChannels, setSelectedChannels] = useState<string[]>(["default"]);
  const [platforms, setPlatforms] = useState<string[]>(["youtube_shorts", "instagram_reels", "x"]);

  const readiness: any[] = readyRes.data?.readiness || [];
  const sources: any[] = sourcesRes.data?.sources || [];
  const jobs: any[] = jobsRes.data?.jobs || [];
  const channels: any[] = channelsRes.data?.channels || [];

  useEffect(() => {
    const hashQuery = window.location.hash.split("?")[1];
    if (!hashQuery) return;
    const params = new URLSearchParams(hashQuery);
    if (params.get("media")) setMediaPath(params.get("media") || "");
    if (params.get("title")) setTitle(params.get("title") || "");
    if (params.get("score")) setScore(params.get("score") || "8");
  }, [refreshKey]);

  const toggle = (list: string[], setList: (v: string[]) => void, item: string) => {
    setList(list.includes(item) ? list.filter((x) => x !== item) : [...list, item]);
  };

  const selectSource = (path: string) => {
    setMediaPath(path);
    const match = sources.find((s) => s.path === path);
    if (match) {
      if (!title) setTitle(match.title || "");
      if (match.score) setScore(String(match.score));
    }
  };

  const syndicate = async () => {
    if (!mediaPath.trim() || !title.trim()) return;
    const res = await run(
      () => api<any>("/publish/syndicate", {
        method: "POST",
        body: JSON.stringify({
          media_path: mediaPath.trim(),
          title: title.trim(),
          channel_ids: selectedChannels,
          platforms,
          score: Number(score) || 8,
        }),
      }),
      "Queued across selected channels and platforms",
    );
    if (res) refresh();
  };

  return (
    <div className="content-wrap">
      <SectionTitle
        eyebrow="Multi-Channel · Multi-Platform"
        title={<>Distribute <GradientText>Everywhere</GradientText></>}
        description="Pick any rendered clip or Studio video, select your channels and platforms (YouTube Shorts Private-first → Instagram Reels → X), and queue uploads."
      />
      <div className="two-col">
        <Panel title="1. Choose Video & Targets" subtitle="Pick from your ready clips or rendered Studio videos below">
          {sources.length > 0 && (
            <SelectInput
              label="Pick a ready clip or rendered video"
              value={mediaPath}
              onChange={selectSource}
              options={[["", "Choose a video…"], ...sources.map((s) => [s.path, s.label] as [string, string])]}
            />
          )}
          <TextInput label="Video file path" value={mediaPath} onChange={setMediaPath} placeholder="Auto-filled when you pick a clip or click Distribute" />
          <TextInput label="Title / Caption" value={title} onChange={setTitle} placeholder="Epic GTA 6 Moment!" />
          <TextInput label="Virality / QA Score (0-10)" value={score} onChange={setScore} />
          <div className="field">
            <span>Channels</span>
            <div className="button-row">
              {(channels.length ? channels : [{ channel_id: "default", name: "Default" }]).map((ch: any) => {
                const active = selectedChannels.includes(ch.channel_id);
                return (
                  <button key={ch.channel_id} type="button" className={`chip-toggle ${active ? "active" : ""}`} onClick={() => toggle(selectedChannels, setSelectedChannels, ch.channel_id)}>
                    {active && <Check size={13} />}
                    {ch.name}
                  </button>
                );
              })}
            </div>
          </div>
          <div className="field">
            <span>Platforms</span>
            <div className="button-row">
              {[["youtube_shorts", "YouTube Shorts (Private)"], ["instagram_reels", "Instagram Reels"], ["x", "X (Twitter)"]].map(([id, label]) => {
                const active = platforms.includes(id);
                return (
                  <button key={id} type="button" className={`chip-toggle ${active ? "active" : ""}`} onClick={() => toggle(platforms, setPlatforms, id)}>
                    {active && <Check size={13} />}
                    {label}
                  </button>
                );
              })}
            </div>
          </div>
          <StarBorderButton onClick={() => void syndicate()} icon={<Sparkles size={15} />}>Queue Distribution</StarBorderButton>
        </Panel>

        <Panel title="Account & Token Status" subtitle="Per-channel upload readiness (configure credentials in workspaces/credentials or .env)">
          {readiness.map((r, i) => (
            <div key={i} className="provider-row">
              <div className="provider-mini"><div className={`provider-light ${r.ready ? "green" : "amber"}`} /><div><b>{r.channel_name} · {r.platform}</b><span>{r.detail}</span></div></div>
              <Badge tone={r.ready ? "green" : "amber"}>{r.ready ? "Connected" : "Needs Credentials"}</Badge>
            </div>
          ))}
        </Panel>
      </div>
      <Panel title="2. Distribution Queue" subtitle="YouTube Shorts always upload as PRIVATE first so you can review before going public">
        {jobs.length === 0 ? (
          <EmptyState icon={<Download size={19} />} title="No distribution jobs" detail="Pick a video above and click Queue Distribution." />
        ) : (
          <div className="job-list">
            {jobs.map((j) => (
              <article key={j.job_id} className="job-card">
                <div className="job-main">
                  <div className="job-title-line"><b>{j.title}</b><Badge tone={j.status === "uploaded_private" ? "green" : j.status === "failed" ? "red" : "amber"}>{j.status}</Badge></div>
                  <span>{j.channel_id} → {j.platform} ({j.privacy}) · score {j.score}/10</span>
                  {j.error && <div className="job-error">{j.error}</div>}
                </div>
                <div className="job-actions">
                  {j.status === "queued" && <Button variant="primary" onClick={() => void run(() => api(`/publish/jobs/${j.job_id}/execute`, { method: "POST" }), "Upload executed").then(() => refresh())}>Upload Now</Button>}
                </div>
              </article>
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}
