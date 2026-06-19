import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import {
  useChannels, useDismissals, useIssues, useOwners, usePriorityDist, useSummary,
} from "../api/client";
import { MetricCard, fmtNum } from "../components/ui";

const TIP = { contentStyle: { background: "#141926", border: "1px solid #252d42", borderRadius: 12, color: "#e2e8f0", fontSize: 12 } };
const ROUTE_COLORS: Record<string, string> = { auto_post: "#34d399", escalate: "#fb7185", re_investigate: "#fbbf24" };
const BAND_COLORS: Record<string, string> = { Critical: "#fb7185", High: "#fb923c", Medium: "#fbbf24", Low: "#38bdf8", Minimal: "#64748b" };

function Card({ title, children, empty }: { title: string; children: React.ReactNode; empty?: boolean }) {
  return (
    <div className="card p-5">
      <h3 className="mb-3 text-sm font-bold text-slate-100">{title}</h3>
      {empty ? <p className="text-sm text-slate-500">No data yet.</p> : children}
    </div>
  );
}

export default function Analytics() {
  const { data: sum } = useSummary();
  const { data: ch } = useChannels();
  const { data: dis } = useDismissals();
  const { data: own } = useOwners();
  const { data: pr } = usePriorityDist();
  const { data: iss } = useIssues();

  const routeData = Object.entries(sum?.by_route ?? {}).map(([name, value]) => ({ name: name.replace(/_/g, " "), key: name, value }));
  const channelData = (ch?.channels ?? []).map((c) => ({ source: c.source, workable: c.workable, noise: c.total - c.workable }));
  const dismissData = Object.entries(dis?.dismissals ?? {}).map(([name, value]) => ({ name: name?.replace(/_/g, " "), value }));
  const ownerData = Object.entries(own?.owners ?? {}).map(([name, value]) => ({ name, value }));
  const prData = pr?.distribution ?? [];
  const issueData = Object.entries(iss?.issues ?? {}).map(([name, value]) => ({ name: name.replace(/_/g, " "), value }));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-slate-100">Analytics</h1>
        <p className="text-sm text-slate-500">Live view of the adjudication desk — computed entirely from tracked cases.</p>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <MetricCard label="Total cases" value={sum?.total_cases ?? 0} />
        <MetricCard label="Workable" value={sum?.workable ?? 0} sub={`${sum?.active ?? 0} active`} accent="text-sky-300" />
        <MetricCard label="Auto-post rate" value={`${Math.round((sum?.auto_post_rate ?? 0) * 100)}%`} accent="text-emerald-300" />
        <MetricCard label="Escalate rate" value={`${Math.round((sum?.escalate_rate ?? 0) * 100)}%`} accent="text-rose-300" />
        <MetricCard label="Grievances" value={sum?.grievances ?? 0} accent="text-fuchsia-300" />
        <MetricCard label="Total reach" value={fmtNum(sum?.total_engagement)} />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card title="Priority distribution (active worklist)" empty={prData.every((p) => p.count === 0)}>
          <ResponsiveContainer width="100%" height={210}>
            <BarChart data={prData} margin={{ left: -16 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#252d42" vertical={false} />
              <XAxis dataKey="band" tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <YAxis tick={{ fill: "#94a3b8", fontSize: 12 }} allowDecimals={false} />
              <Tooltip {...TIP} cursor={{ fill: "#1a2030" }} />
              <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                {prData.map((p) => <Cell key={p.band} fill={BAND_COLORS[p.band] ?? "#64748b"} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </Card>

        <Card title="Routing mix" empty={routeData.length === 0}>
          <ResponsiveContainer width="100%" height={210}>
            <PieChart>
              <Pie data={routeData} dataKey="value" nameKey="name" innerRadius={52} outerRadius={82} paddingAngle={3}>
                {routeData.map((d) => <Cell key={d.key} fill={ROUTE_COLORS[d.key] ?? "#64748b"} />)}
              </Pie>
              <Tooltip {...TIP} />
              <Legend wrapperStyle={{ fontSize: 12, color: "#94a3b8" }} />
            </PieChart>
          </ResponsiveContainer>
        </Card>

        <Card title="Platform mix · workable vs noise" empty={channelData.length === 0}>
          <ResponsiveContainer width="100%" height={210}>
            <BarChart data={channelData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#252d42" vertical={false} />
              <XAxis dataKey="source" tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <YAxis tick={{ fill: "#94a3b8", fontSize: 12 }} allowDecimals={false} />
              <Tooltip {...TIP} cursor={{ fill: "#1a2030" }} />
              <Bar dataKey="workable" stackId="a" fill="#6366f1" />
              <Bar dataKey="noise" stackId="a" fill="#334155" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card title="Issue types (workable)" empty={issueData.length === 0}>
          <ResponsiveContainer width="100%" height={Math.max(160, issueData.length * 40)}>
            <BarChart data={issueData} layout="vertical" margin={{ left: 10 }}>
              <XAxis type="number" tick={{ fill: "#94a3b8", fontSize: 12 }} allowDecimals={false} />
              <YAxis type="category" dataKey="name" width={140} tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <Tooltip {...TIP} cursor={{ fill: "#1a2030" }} />
              <Bar dataKey="value" fill="#38bdf8" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Card>

        <Card title="Root-cause owners" empty={ownerData.length === 0}>
          <ResponsiveContainer width="100%" height={Math.max(160, ownerData.length * 40)}>
            <BarChart data={ownerData} layout="vertical" margin={{ left: 10 }}>
              <XAxis type="number" tick={{ fill: "#94a3b8", fontSize: 12 }} allowDecimals={false} />
              <YAxis type="category" dataKey="name" width={160} tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <Tooltip {...TIP} cursor={{ fill: "#1a2030" }} />
              <Bar dataKey="value" fill="#34d399" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Card>

        <Card title="Why noise is dismissed" empty={dismissData.length === 0}>
          <ResponsiveContainer width="100%" height={Math.max(160, dismissData.length * 40)}>
            <BarChart data={dismissData} layout="vertical" margin={{ left: 10 }}>
              <XAxis type="number" tick={{ fill: "#94a3b8", fontSize: 12 }} allowDecimals={false} />
              <YAxis type="category" dataKey="name" width={150} tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <Tooltip {...TIP} cursor={{ fill: "#1a2030" }} />
              <Bar dataKey="value" fill="#64748b" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Card>
      </div>
    </div>
  );
}
