import { useEffect, useState } from "react";
import { ArrowRight, Check, Clapperboard, Plus, RefreshCw } from "lucide-react";
import { api } from "../api";
import { TrimWaveformBar } from "../components/MotionPrimitives";
import { Badge, Button, EmptyState, FilePicker, Panel, SectionTitle, SelectInput, TextInput, pluralize, useResource } from "../ui";
import type { PageProps } from "../ui";

export function ClipperPage({ refreshKey, run, refresh, navigate }: PageProps) {
  const statusRes = useResource<any>("/clipper/status", refreshKey);
  const clipsRes = useResource<any>("/clipper/clips", refreshKey);
  const channelsRes = useResource<any>("/channels", refreshKey);
  const [source, setSource] = useState("");
  const [mode, setMode] = useState<"upload" | "url" | "path">("upload");
  const [channelId, setChannelId] = useState("default");
  const [startSec, setStartSec] = useState("0");
  const [endSec, setEndSec] = useState("52");
  const [selectedId, setSelectedId] = useState("");
  const [trimStart, setTrimStart] = useState("0");
  const [trimEnd, setTrimEnd] = useState("52");

  const status = statusRes.data || {};
  const clips: any[] = clipsRes.data?.clips || [];
  const channels: any[] = channelsRes.data?.channels || [];
  const looks: any[] = status.looks || [];
  const selected = clips.find((c) => c.clip_id === selectedId) || clips[0] || null;

  useEffect(() => {
    if (selected) {
      setTrimStart(String(selected.trim_start_seconds ?? 0));
      setTrimEnd(String(selected.trim_end_seconds ?? 52));
    }
  }, [selected?.clip_id, selected?.trim_start_seconds, selected?.trim_end_seconds]);

  const uploadFile = async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    form.append("channel_id", channelId);
    form.append("start_seconds", startSec || "0");
    form.append("end_seconds", endSec || "52");
    const created = await run(() => api<any>("/clipper/upload", { method: "POST", body: form }), `Uploaded ${file.name}`);
    if (created?.clip_id) {
      setSelectedId(created.clip_id);
      refresh();
    }
  };

  const ingest = async () => {
    if (!source.trim()) return;
    const created = await run(
      () => api<any>("/clipper/ingest", {
        method: "POST",
        body: JSON.stringify({
          channel_id: channelId,
          source: source.trim(),
          is_url: mode === "url",
          start_seconds: Number(startSec) || 0,
          end_seconds: Number(endSec) || 52,
        }),
      }),
      "Clip added to review queue",
    );
    if (created?.clip_id) {
      setSelectedId(created.clip_id);
      setSource("");
      refresh();
    }
  };

  const updateClip = async (clipId: string, patch: Record<string, any>, msg: string) => {
    const res = await run(() => api(`/clipper/clips/${clipId}`, { method: "PATCH", body: JSON.stringify(patch) }), msg);
    if (res) refresh();
  };

  const renderClip = async (clipId: string) => {
    const res = await run(() => api(`/clipper/clips/${clipId}/render`, { method: "POST" }), "9:16 clip rendered (-14 LUFS)");
    if (res) refresh();
  };

  const sendToDistribute = (clip: any) => {
    const media = clip.rendered_path || clip.raw_path;
    const title = clip.analysis?.title || clip.clip_id;
    const score = clip.analysis?.score ?? 8;
    navigate(`distribute?media=${encodeURIComponent(media)}&title=${encodeURIComponent(title)}&score=${score}`);
  };

  return (
    <div className="content-wrap">
      <SectionTitle
        eyebrow="Live & VOD"
        title="Clipper"
        description="Upload a video, paste a stream or VOD link, or connect OBS — then trim on pauses, switch looks, render 9:16, and send to Distribution."
      />
      <div className="two-col">
        <Panel title="1. Add footage" subtitle="Pick a video file from your device, paste a URL, or use OBS Replay Buffer">
          <div className="two-col">
            <SelectInput
              label="Channel"
              value={channelId}
              onChange={setChannelId}
              options={(channels.length ? channels : [{ channel_id: "default", name: "Default Channel", handle: "@default" }]).map((ch: any) => [ch.channel_id, `${ch.name} (${ch.handle || ch.channel_id})`])}
            />
            <SelectInput
              label="Input method"
              value={mode}
              onChange={(v) => setMode(v as "upload" | "url" | "path")}
              options={[["upload", "Upload video file"], ["url", "Paste stream or video URL"], ["path", "Local file path"]]}
            />
          </div>
          <div className="two-col">
            <TextInput label="Start (sec)" value={startSec} onChange={setStartSec} />
            <TextInput label="End (sec)" value={endSec} onChange={setEndSec} />
          </div>
          {mode === "upload" ? (
            <FilePicker accept="video/*" label="Choose MP4 / MKV / MOV file" onFiles={(files) => void uploadFile(files[0])} />
          ) : (
            <div className="stack">
              <TextInput
                label={mode === "url" ? "YouTube / Twitch / Kick URL" : "Local file path"}
                value={source}
                onChange={setSource}
                placeholder={mode === "url" ? "https://youtube.com/watch?v=..." : "C:\\streams\\vod.mp4"}
              />
              <Button variant="primary" onClick={() => void ingest()} icon={<Plus size={16} strokeWidth={1.5} />}>Add clip</Button>
            </div>
          )}
        </Panel>

        <Panel title="Live OBS & Hype meter" subtitle={status.current_activity || "Ready for live stream or VOD"}>
          <div className="provider-row">
            <div className="provider-mini"><div className={`provider-light ${status.obs_connected ? "green" : "gray"}`} /><div><b>OBS WebSocket</b><span>Port 4455 · Replay Buffer {status.replay_buffer_active ? "on" : "off"}</span></div></div>
            <Badge tone={status.obs_connected ? "green" : "neutral"}>{status.obs_connected ? "Connected" : "Standby"}</Badge>
          </div>
          <div className="provider-row">
            <div className="provider-mini"><div className={`provider-light ${status.mic_connected ? "green" : "gray"}`} /><div><b>Mic &amp; chat hype</b><span className="tabular-nums">{status.current_mic_db ?? -60} dB (shout &gt; {status.shout_threshold_db ?? -13} dB)</span></div></div>
            <Badge tone="neutral"><span className="tabular-nums">{status.chat_msgs_per_10s ?? 0}</span> chat/10s</Badge>
          </div>
          <div className="provider-row">
            <div className="provider-mini"><div className="provider-light green" /><div><b>Clips ready</b><span>{pluralize(clips.length, "clip")} in queue</span></div></div>
            <Button onClick={refresh} icon={<RefreshCw size={16} strokeWidth={1.5} />}>Refresh</Button>
          </div>
        </Panel>
      </div>

      <Panel title="2. Review, render 9:16 & send" subtitle="Select any clip on the left to preview, trim, change look, and send to YouTube, Reels, or X">
        {clips.length === 0 ? (
          <EmptyState icon={<Clapperboard size={16} strokeWidth={1.5} />} title="No clips yet" detail="Upload a video file or paste a stream URL above to create your first clip." />
        ) : (
          <div className="two-col">
            <div className="job-list">
              {clips.map((clip) => (
                <article
                  key={clip.clip_id}
                  role="button"
                  tabIndex={0}
                  className="job-card"
                  style={{ cursor: "pointer", borderColor: selected?.clip_id === clip.clip_id ? "var(--accent)" : undefined }}
                  onClick={() => setSelectedId(clip.clip_id)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault();
                      setSelectedId(clip.clip_id);
                    }
                  }}
                >
                  <div className="job-main">
                    <div className="job-title-line">
                      <b>{clip.analysis?.title || clip.clip_id}</b>
                      <Badge tone={clip.status === "approved" ? "green" : clip.status === "rejected" ? "red" : "amber"}>{clip.status}</Badge>
                    </div>
                    <span>{clip.channel_id} · <span className="mono-readout">{clip.duration_seconds}s</span> · {clip.look_id}</span>
                    <small>{clip.rendered_path ? "9:16 rendered" : "Raw clip"} · Score: {clip.analysis?.score ?? "unscored"}/10</small>
                  </div>
                </article>
              ))}
            </div>
            {selected && (
              <div className="stack">
                <video key={selected.rendered_path || selected.raw_path} controls style={{ width: "100%", maxHeight: 360, borderRadius: 8, background: "#000" }} src={`/api/clipper/clips/${selected.clip_id}/video`} />
                <TrimWaveformBar durationSec={selected.duration_seconds || 60} startSec={Number(trimStart) || 0} endSec={Number(trimEnd) || 52} />
                <div className="two-col">
                  <TextInput label="Trim start (sec)" value={trimStart} onChange={setTrimStart} />
                  <TextInput label="Trim end (sec)" value={trimEnd} onChange={setTrimEnd} />
                </div>
                <SelectInput
                  label="Look preset"
                  value={selected.look_id}
                  onChange={(v) => void updateClip(selected.clip_id, { look_id: v }, "Look updated")}
                  options={(looks.length ? looks : [{ look_id: "neon_hype", name: "Neon Hype" }]).map((l: any) => [l.look_id, l.name || l.look_id])}
                />
                <div className="button-row">
                  <Button onClick={() => void updateClip(selected.clip_id, { trim_start_seconds: Number(trimStart), trim_end_seconds: Number(trimEnd) }, "Trim saved")}>Save trim</Button>
                  <Button onClick={() => void renderClip(selected.clip_id)} icon={<Clapperboard size={16} strokeWidth={1.5} />}>Render 9:16</Button>
                  <Button onClick={() => void updateClip(selected.clip_id, { status: "approved" }, "Clip approved")} icon={<Check size={16} strokeWidth={1.5} />}>Approve</Button>
                  <Button variant="primary" onClick={() => sendToDistribute(selected)} icon={<ArrowRight size={16} strokeWidth={1.5} />}>Distribute</Button>
                  <Button variant="danger" onClick={() => void updateClip(selected.clip_id, { status: "rejected" }, "Clip rejected")}>Reject</Button>
                </div>
              </div>
            )}
          </div>
        )}
      </Panel>
    </div>
  );
}
