import { ImagePlus, Loader2, Plus, Sparkles, X } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useCreateComplaint } from "../api/client";
import type { Attachment } from "../types";

const PLATFORMS = [
  ["twitter", "X / Twitter"], ["instagram", "Instagram"], ["facebook", "Facebook"],
  ["youtube", "YouTube"], ["reddit", "Reddit"], ["linkedin", "LinkedIn"],
  ["app_store", "App Store"], ["play_store", "Play Store"], ["other", "Other"],
];

const EMPTY = {
  post_url: "", platform: "twitter", author_handle: "", author_name: "",
  author_followers: "", content: "", posted_at: "",
  likes: "", comments: "", shares: "", views: "",
};

function Label({ children }: { children: React.ReactNode }) {
  return <label className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-slate-500">{children}</label>;
}

export default function NewComplaintModal({ onClose }: { onClose: () => void }) {
  const [f, setF] = useState({ ...EMPTY });
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const create = useCreateComplaint();
  const nav = useNavigate();
  const set = (k: string, v: string) => setF((s) => ({ ...s, [k]: v }));
  const num = (v: string) => (v === "" ? 0 : Math.max(0, parseInt(v, 10) || 0));

  function submit() {
    if (!f.content.trim()) return;
    create.mutate(
      {
        post_url: f.post_url.trim(),
        platform: f.platform,
        author_handle: f.author_handle.trim(),
        author_name: f.author_name.trim(),
        author_followers: f.author_followers === "" ? undefined : num(f.author_followers),
        content: f.content.trim(),
        posted_at: f.posted_at ? new Date(f.posted_at).toISOString() : undefined,
        attachments: attachments.filter((a) => a.url.trim()),
        engagement: { likes: num(f.likes), comments: num(f.comments), shares: num(f.shares), views: num(f.views) },
      },
      { onSuccess: (r: any) => { onClose(); nav(`/case/${r.case_id}`); } }
    );
  }

  const input = "w-full rounded-lg border border-ink-700 bg-ink-850 px-3 py-2 text-sm text-slate-200 outline-none placeholder:text-slate-600 focus:border-indigo-500/60";

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink-950/70 p-4 backdrop-blur-sm" onClick={onClose}>
      <div className="card my-6 w-full max-w-2xl p-6 shadow-glow" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500/15 ring-1 ring-indigo-500/30">
              <Sparkles className="h-5 w-5 text-indigo-300" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-slate-100">Log a social complaint</h2>
              <p className="text-xs text-slate-500">The agent structures the content, adjudicates it, and starts tracking attention.</p>
            </div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-500 hover:bg-ink-800 hover:text-slate-300"><X className="h-4 w-4" /></button>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <div className="md:col-span-1">
            <Label>Platform</Label>
            <select value={f.platform} onChange={(e) => set("platform", e.target.value)} className={input}>
              {PLATFORMS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </div>
          <div className="md:col-span-2">
            <Label>Post URL</Label>
            <input value={f.post_url} onChange={(e) => set("post_url", e.target.value)} placeholder="https://x.com/user/status/…" className={input} />
          </div>
        </div>

        <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-3">
          <div><Label>Author handle</Label><input value={f.author_handle} onChange={(e) => set("author_handle", e.target.value)} placeholder="@handle" className={input} /></div>
          <div><Label>Author name</Label><input value={f.author_name} onChange={(e) => set("author_name", e.target.value)} placeholder="Display name" className={input} /></div>
          <div><Label>Followers</Label><input value={f.author_followers} onChange={(e) => set("author_followers", e.target.value)} inputMode="numeric" placeholder="e.g. 42000" className={input} /></div>
        </div>

        <div className="mt-3">
          <Label>Post content</Label>
          <textarea value={f.content} onChange={(e) => set("content", e.target.value)} rows={4}
            placeholder="Paste the post text (and any visible comments) here…" className={input} />
        </div>

        <div className="mt-3">
          <div className="flex items-center justify-between">
            <Label>Attachments</Label>
            <button onClick={() => setAttachments((a) => [...a, { kind: "image", url: "", caption: "" }])}
              className="text-xs text-indigo-300 hover:text-indigo-200"><Plus className="mr-1 inline h-3 w-3" />add</button>
          </div>
          {attachments.length === 0 && <p className="text-xs text-slate-600"><ImagePlus className="mr-1 inline h-3.5 w-3.5" />image / video URLs (optional)</p>}
          <div className="space-y-2">
            {attachments.map((a, i) => (
              <div key={i} className="flex gap-2">
                <select value={a.kind} onChange={(e) => setAttachments((s) => s.map((x, j) => j === i ? { ...x, kind: e.target.value } : x))}
                  className={`${input} w-28`}>
                  <option value="image">image</option><option value="video">video</option><option value="link">link</option>
                </select>
                <input value={a.url} onChange={(e) => setAttachments((s) => s.map((x, j) => j === i ? { ...x, url: e.target.value } : x))}
                  placeholder="https://…" className={input} />
                <button onClick={() => setAttachments((s) => s.filter((_, j) => j !== i))} className="rounded-lg px-2 text-slate-500 hover:text-rose-300"><X className="h-4 w-4" /></button>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-4">
          <Label>Engagement (at time of capture)</Label>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {[["likes", "Likes"], ["comments", "Comments"], ["shares", "Reshares"], ["views", "Views"]].map(([k, l]) => (
              <div key={k}>
                <input value={(f as any)[k]} onChange={(e) => set(k, e.target.value)} inputMode="numeric" placeholder="0" className={input} />
                <div className="mt-1 text-center text-[10px] uppercase tracking-wide text-slate-600">{l}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
          <div><Label>Posted at (optional)</Label><input type="datetime-local" value={f.posted_at} onChange={(e) => set("posted_at", e.target.value)} className={input} /></div>
        </div>

        {create.isError && <p className="mt-3 text-xs text-rose-400">{(create.error as Error).message}</p>}

        <div className="mt-5 flex items-center justify-end gap-2">
          <button onClick={onClose} className="btn-ghost">Cancel</button>
          <button onClick={submit} disabled={!f.content.trim() || create.isPending} className="btn-primary">
            {create.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            Analyze &amp; adjudicate
          </button>
        </div>
      </div>
    </div>
  );
}
