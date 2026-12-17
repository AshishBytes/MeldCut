import { useState } from "react";
import { Check, Plus, RefreshCw, ShieldCheck } from "lucide-react";
import { api } from "../api";
import { GradientText } from "../components/MotionPrimitives";
import { Badge, Button, Panel, SectionTitle, SelectInput, TextInput, useResource } from "../ui";
import type { PageProps } from "../ui";

const LABEL_MAP: Record<string, string> = {
  understand_audio: "Audio Understanding & Captions",
  score_virality: "Clip Virality Scoring",
  plan_edit: "Edit Storyboard Planning",
  critic_review: "Critic QA Review",
  python: "Python Runtime",
  ffmpeg: "FFmpeg / FFprobe",
  gpu: "NVIDIA GPU (CUDA)",
  pycaps: "PyCaps / Whisper",
  remotion: "Remotion Renderer",
  ai_providers: "AI Providers",
  channels: "Channel Profiles",
  disk: "Workspace Disk Space",
};

const formatLabel = (key: string) =>
  LABEL_MAP[key] || key.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());

export function ChannelsAIPage({ refreshKey, run, refresh }: PageProps) {
  const doctorRes = useResource<any>("/doctor", refreshKey);
  const providersRes = useResource<any>("/ai-providers", refreshKey);
  const channelsRes = useResource<any>("/channels", refreshKey);

  const [cid, setCid] = useState("");
  const [cname, setCname] = useState("");
  const [handle, setHandle] = useState("");
  const [language, setLanguage] = useState("Roman Hinglish");
  const [platforms, setPlatforms] = useState<string[]>(["youtube_shorts", "instagram_reels", "x"]);
  const [minScore, setMinScore] = useState("6");

  const doctor = doctorRes.data;
  const provData = providersRes.data;
  const channels: any[] = channelsRes.data?.channels || [];
  const providersObj: Record<string, any> = provData?.providers || {};
  const taskRoutes: Record<string, any> = provData?.task_routes || {};

  const togglePlat = (id: string) => {
    setPlatforms((curr) => (curr.includes(id) ? curr.filter((x) => x !== id) : [...curr, id]));
  };

  const saveChannel = async () => {
    if (!cid.trim() || !cname.trim()) return;
    const res = await run(
      () => api("/channels", {
        method: "POST",
        body: JSON.stringify({
          channel_id: cid.trim().toLowerCase(),
          name: cname.trim(),
          handle: handle.trim() || `@${cid.trim().toLowerCase()}`,
          language,
          caption_language: language,
          target_platforms: platforms.length ? platforms : ["youtube_shorts"],
          upload_policy: { privacy: "private", min_score: Number(minScore) || 6 },
        }),
      }),
      "Channel saved to config/channels.json",
    );
    if (res) { setCid(""); setCname(""); setHandle(""); refresh(); }
  };

  const updateRoute = async (task: string, provider: string) => {
    const res = await run(
      () => api("/ai-providers", {
        method: "PUT",
        body: JSON.stringify({
          enabled: { [provider]: true },
          task_routes: { [task]: { provider } },
        }),
      }),
      `Updated ${formatLabel(task)} → ${provider}`,
    );
    if (res) refresh();
  };

  return (
    <div className="content-wrap">
      <SectionTitle
        eyebrow="Setup & Health"
        title={<>Channels, <GradientText>AI Brain &amp; Doctor</GradientText></>}
        description="Add multiple channels, choose which AI model runs each step, and verify your PC/GPU/FFmpeg setup in one place."
        actions={<Button onClick={refresh} icon={<RefreshCw size={14} />}>Run Doctor</Button>}
      />

      <div className="two-col">
        <Panel title="Add or Update Channel" subtitle="Each channel has its own handle, caption style, and platforms">
          <div className="two-col">
            <TextInput label="Channel ID (lowercase)" value={cid} onChange={setCid} placeholder="gaming_hindi" />
            <TextInput label="Display Name" value={cname} onChange={setCname} placeholder="Gaming Hindi" />
          </div>
          <div className="two-col">
            <TextInput label="Handle / Watermark" value={handle} onChange={setHandle} placeholder="@gaminghindi" />
            <TextInput label="Caption Language" value={language} onChange={setLanguage} placeholder="Roman Hinglish / English" />
          </div>
          <TextInput label="Auto-upload min score (1-10)" value={minScore} onChange={setMinScore} />
          <div className="field">
            <span>Target Platforms</span>
            <div className="button-row">
              {[["youtube_shorts", "YouTube Shorts"], ["instagram_reels", "Instagram Reels"], ["x", "X (Twitter)"]].map(([id, label]) => {
                const active = platforms.includes(id);
                return (
                  <button key={id} type="button" className={`chip-toggle ${active ? "active" : ""}`} onClick={() => togglePlat(id)}>
                    {active && <Check size={13} />}
                    {label}
                  </button>
                );
              })}
            </div>
          </div>
          <Button variant="primary" onClick={() => void saveChannel()} icon={<Plus size={15} />}>Save Channel</Button>
        </Panel>

        <Panel title="Configurable AI Brain" subtitle="Choose which AI provider handles audio, scoring, planning, and critic QA">
          {Object.entries(taskRoutes).map(([task, route]: [string, any]) => (
            <SelectInput
              key={task}
              label={formatLabel(task)}
              value={route.provider}
              onChange={(prov) => void updateRoute(task, prov)}
              options={Object.keys(providersObj).map((name) => [
                name,
                `${name} (${providersObj[name].configured ? "key ready" : "add key in .env"})`,
              ])}
            />
          ))}
          <div className="notice-box"><ShieldCheck size={15} /><span>API keys stay in your local <code>.env</code> file and are never sent to the browser.</span></div>
        </Panel>
      </div>

      <div className="two-col">
        <Panel title="Configured Channels" subtitle={`${channels.length} channel(s) ready`}>
          <div className="job-list">
            {channels.map((ch) => (
              <div key={ch.channel_id} className="provider-row">
                <div className="provider-mini">
                  <div className={`provider-light ${ch.enabled ? "green" : "gray"}`} />
                  <div>
                    <b>{ch.name} ({ch.handle})</b>
                    <span>{ch.caption_language} · {(ch.target_platforms || []).join(", ")} · Min score {ch.upload_policy?.min_score ?? 6}/10</span>
                  </div>
                </div>
                <Badge tone={ch.enabled ? "green" : "neutral"}>{ch.upload_policy?.privacy || "private"}</Badge>
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="System Doctor" subtitle={doctor ? `Overall: ${doctor.overall.toUpperCase()}` : "Checking..."}>
          <div className="job-list">
            {(doctor?.checks || []).map((chk: any) => (
              <div key={chk.name} className="provider-row">
                <div className="provider-mini">
                  <div className={`provider-light ${chk.status === "ok" ? "green" : chk.status === "warn" ? "amber" : "gray"}`} />
                  <div>
                    <b>{formatLabel(chk.name)}</b>
                    <span>{chk.summary}{chk.fix ? ` — Fix: ${chk.fix}` : ""}</span>
                  </div>
                </div>
                <Badge tone={chk.status === "ok" ? "green" : chk.status === "warn" ? "amber" : "red"}>{chk.status}</Badge>
              </div>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}
