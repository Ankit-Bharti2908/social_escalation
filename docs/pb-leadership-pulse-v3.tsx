import React, { useState, useMemo, useEffect } from "react";
import { AreaChart, Area, LineChart, Line, XAxis, ResponsiveContainer, Tooltip } from "recharts";
import {
  Megaphone, ChevronDown, ChevronRight, Calendar, Info, Send, AlertOctagon, Clock,
  Hourglass, Loader, X, CheckCircle2,
} from "lucide-react";

/* ============================================================
   FILE → DATA
   ============================================================ */
const FILE_CANDIDATES = [
  "Tickets_ 01 Jun TO 15 Jun_1781690958.xlsx",
  "Tickets_ (01 Jun TO 15 Jun)_1781690958.xlsx",
];

// ============================================================
// Two-level issue taxonomy, now BU-AWARE: each BU has its own
// specific issue vocabulary (e.g. Health -> "Annual health
// checkup related", "Refund related") instead of one flat list.
// Order matters within each BU's rule set — first match wins.
// ============================================================
const BU_ISSUE_RULES = {
  Health: [
    { sub: "Annual health checkup related", kw: ["annual health checkup", "health checkup", "free checkup", "preventive checkup"] },
    { sub: "Cashless claim denied", kw: ["cashless", "tpa", "pre-auth", "preauth"] },
    { sub: "Claim reimbursement pending", kw: ["claim pending", "reimbursement", "claim amount", "claim not", "claim status", "claim no", "claim number"] },
    { sub: "Major treatment / surgery claim", kw: ["cancer", "surgery", "operated", "operation", "knee replacement", "hip replacement", "icu", "chemo", "dialysis", "admitted in hospital", "discharge summary", "surgical"] },
    { sub: "Refund related", kw: ["refund", "money back", "amount deducted"] },
    { sub: "Policy document / copy", kw: ["policy copy", "policy document", "send my policy"] },
    { sub: "Renewal / premium issue", kw: ["renewal", "premium hike", "premium increased"] },
    { sub: "Mis-selling complaint", kw: ["mis-sold", "mis sold", "never asked for", "without consent", "agent promised"] },
    { sub: "General service issue", kw: [] }, // fallback within BU
  ],
  Motor: [
    { sub: "Claim pending / surveyor delay", kw: ["surveyor", "claim pending", "accident", "car claim"] },
    { sub: "Endorsement not processed", kw: ["endorsement"] },
    { sub: "Refund related", kw: ["refund", "money back"] },
    { sub: "Renewal / premium issue", kw: ["renewal", "premium hike", "premium increased"] },
    { sub: "Mis-selling complaint", kw: ["mis-sold", "mis sold", "without consent"] },
    { sub: "General service issue", kw: [] },
  ],
  "Two Wheeler": [
    { sub: "Claim pending / surveyor delay", kw: ["surveyor", "claim pending", "accident", "bike claim"] },
    { sub: "Endorsement not processed", kw: ["endorsement"] },
    { sub: "Refund related", kw: ["refund", "money back"] },
    { sub: "Renewal / premium issue", kw: ["renewal", "premium hike"] },
    { sub: "General service issue", kw: [] },
  ],
  "Term Life": [
    { sub: "Death claim pending", kw: ["death claim", "nominee claim"] },
    { sub: "Mis-selling complaint", kw: ["mis-sold", "mis sold", "never asked for", "without consent"] },
    { sub: "Policy document / copy", kw: ["policy copy", "policy document"] },
    { sub: "Refund related", kw: ["refund", "free look", "cancel my policy"] },
    { sub: "Renewal / premium issue", kw: ["renewal", "premium hike"] },
    { sub: "General service issue", kw: [] },
  ],
  Investments: [
    { sub: "KYC verification pending", kw: ["kyc"] },
    { sub: "Redemption / withdrawal delay", kw: ["redemption", "withdrawal"] },
    { sub: "NAV / statement dispute", kw: ["nav", "statement"] },
    { sub: "Unsubscribe / opt-out", kw: ["unsubscribe", "stop calling", "stop messaging", "remove my number"] },
    { sub: "General service issue", kw: [] },
  ],
  Travel: [
    { sub: "Claim pending", kw: ["claim pending", "trip cancel", "baggage"] },
    { sub: "Refund related", kw: ["refund"] },
    { sub: "Policy document / copy", kw: ["policy copy"] },
    { sub: "General service issue", kw: [] },
  ],
  Unclassified: [
    { sub: "Unsubscribe / opt-out", kw: ["unsubscribe", "stop calling", "stop messaging", "remove my number", "do not call"] },
    { sub: "General complaint", kw: [] },
  ],
};
function inferBUIssue(bu, msg) {
  const m = (msg || "").toLowerCase();
  const rules = BU_ISSUE_RULES[bu] || BU_ISSUE_RULES.Unclassified;
  for (const r of rules) {
    if (r.kw.length === 0) continue; // skip fallback on first pass
    if (r.kw.some((k) => m.includes(k))) return r.sub;
  }
  const fallback = rules.find((r) => r.kw.length === 0);
  return fallback ? fallback.sub : "General service issue";
}

const BU_RULES = [
  {
    bu: "Health",
    kw: [
      "health insurance", "health policy", "cashless", "hospital", "tpa", "pre-auth", "preauth", "wellness", "mediclaim",
      "star health", "hdfc ergo", "care health", "niva bupa", "aditya birla health", "manipal cigna", "max bupa", "religare health",
      "cancer", "surgery", "operated", "operation", "knee replacement", "hip replacement", "icu", "treatment cost", "discharge summary",
      "medical bill", "surgical", "chemo", "dialysis", "diagnosis", "admitted in hospital", "health checkup", "checkup",
    ],
  },
  {
    bu: "Motor",
    kw: [
      "motor", "car insurance", "surveyor", "vehicle insurance", "vehicle damage", "car damage", "car repair", "third party",
      "bajaj allianz", "icici lombard", "tata aig", "future generali", "national insurance", "united india",
      "accident", "dent", "scratch", "windshield", "garage", "cashless garage", "own damage",
    ],
  },
  {
    bu: "Two Wheeler",
    kw: ["two wheeler", "bike insurance", "bike policy", "scooter", "bike claim", "scooter claim", "bike damage"],
  },
  {
    bu: "Term Life",
    kw: [
      "term insurance", "term plan", "life insurance", "sum assured", "nominee", "death claim",
      "max life", "hdfc life", "icici prudential", "tata aia", "lic", "pnb metlife", "bajaj allianz life",
    ],
  },
  {
    bu: "Investments",
    kw: ["investment", "mutual fund", "nav", "kyc", "redemption", "withdrawal", "sip", "elss", "ulip", "portfolio"],
  },
  {
    bu: "Travel",
    kw: ["travel insurance", "trip", "flight delay", "baggage", "trip cancellation", "visa insurance"],
  },
];
function inferBU(msg) {
  if (!msg) return "Unclassified";
  const m = msg.toLowerCase();
  for (const r of BU_RULES) if (r.kw.some((k) => m.includes(k))) return r.bu;
  return "Unclassified";
}

function inferCategory(row) {
  const msg = (row.Message || "").toLowerCase();
  const cls = (row.Classifications || "").toLowerCase();
  if (cls.includes("non workable")) return "spam";
  if (!msg || msg.length < 2) return "spam";
  if (row.Sentiment === "Positive") return "appreciation";
  const l1Signals = ["policy copy", "status of my policy", "receipt", "renewal link", "how do i", "where can i", "share my policy"];
  if (row.Sentiment === "Neutral" && l1Signals.some((s) => msg.includes(s))) return "l1";
  if (row.Sentiment === "Negative") return "complaint";
  return "l1";
}

function parseDate(s) {
  if (!s) return null;
  const [datePart, timePart] = s.split(" ");
  if (!datePart) return null;
  const [d, m, y] = datePart.split("/").map(Number);
  if (!d || !m || !y) return null;
  const [hh, mm, ss] = (timePart || "0:0:0").split(":").map(Number);
  return new Date(y, m - 1, d, hh || 0, mm || 0, ss || 0);
}
function fmtDateInput(d) { return d.toISOString().slice(0, 10); }

const RISK_KW = ["irdai", "irda", "consumer court", "fraud", "robbery", "legal action", "senior citizen", "admitted", "police"];
function riskFlags(msg) {
  const m = (msg || "").toLowerCase();
  return RISK_KW.filter((k) => m.includes(k));
}

// ============================================================
// MOCK REPLY GENERATOR — placeholder for the real crawler+replier
// integration. Most rows in the source export only carry an
// `Is Responded = True` flag without the actual reply text, so
// this fills a believable PB-style reply for demo purposes.
// SWAP THIS: once the crawler/auto-replier writes real reply
// text back into the sheet (or a live feed/API), replace this
// function's output with that real value — the rest of the
// dashboard (ticker, thread modal) already expects the same
// shape: { lastReply, lastRepliedBy, lastReplyDate }.
// ============================================================
const MOCK_REPLY_TEMPLATES = {
  complaint: [
    "We're sorry for the inconvenience caused. Could you please DM your registered mobile number and policy number so our team can assist you on priority?",
    "We understand your concern and have escalated this to the concerned team. Please share your policy number via DM for a quicker resolution.",
    "Apologies for the delay. Our team is looking into this on priority — kindly share your registered contact details in DM.",
    "We've forwarded your concern to our support team. Please share your policy/ticket number via DM so we can expedite this.",
  ],
  l1: [
    "Hi! Please DM your registered mobile number and policy number — we'll share the requested details right away.",
    "Sure, please share your policy number via DM and we'll get this sorted for you.",
    "Hi, kindly DM your registered number so we can look into this for you.",
  ],
  appreciation: [
    "Thank you so much for the kind words — really glad we could help! 🙏",
    "We're so happy to hear this! Thank you for trusting Policybazaar.",
    "Glad we could be of help. Thank you for your support!",
  ],
};
const AGENTS = ["Drishti Gandhi", "Rohit Sharma", "Anjali Verma", "Karan Mehta", "Priya Singh"];
function mockReply(category, seedNum) {
  const pool = MOCK_REPLY_TEMPLATES[category] || MOCK_REPLY_TEMPLATES.l1;
  const text = pool[Math.floor(seeded(seedNum * 53) * pool.length)];
  const agent = AGENTS[Math.floor(seeded(seedNum * 67) * AGENTS.length)];
  return { text, agent };
}

export default function App() {
  const [rows, setRows] = useState(null);
  const [loadErr, setLoadErr] = useState(null);
  const [dateFrom, setDateFrom] = useState(null);
  const [dateTo, setDateTo] = useState(null);
  const [buFilter, setBuFilter] = useState(null);
  const [expandedId, setExpandedId] = useState(null);
  const [threadItem, setThreadItem] = useState(null);
  const [nudged, setNudged] = useState({});

  useEffect(() => {
    (async () => {
      try {
        if (!window.XLSX) {
          await new Promise((resolve, reject) => {
            const s = document.createElement("script");
            s.src = "https://cdnjs.cloudflare.com/ajax/libs/xlsx/0.18.5/xlsx.full.min.js";
            s.onload = resolve; s.onerror = reject;
            document.head.appendChild(s);
          });
        }
        const XLSX = window.XLSX;
        let buf = null;
        for (const name of FILE_CANDIDATES) {
          try { buf = await window.fs.readFile(name); break; } catch (e) {}
        }
        if (!buf) throw new Error("Could not locate the uploaded ticket file.");
        const wb = XLSX.read(buf, { type: "array" });
        const sheet = wb.Sheets[wb.SheetNames[0]];
        const json = XLSX.utils.sheet_to_json(sheet, { header: 1, defval: "" });
        const rawHeaders = json[0];
        const seen = new Set();
        const colIdx = [];
        rawHeaders.forEach((h, i) => { if (!seen.has(h)) { seen.add(h); colIdx.push(i); } });
        const headers = colIdx.map((i) => rawHeaders[i]);

        const parsed = json.slice(1).map((r, i) => {
          const obj = {};
          colIdx.forEach((ci, hi) => { obj[headers[hi]] = r[ci]; });
          const created = parseDate(obj["Ticket Created Time"]);
          const msg = obj["Message"] || obj["Description"] || obj["Title"] || "";
          const category = inferCategory(obj);
          const bu = category === "spam" ? null : inferBU(msg);
          const issueSub = category === "complaint" ? inferBUIssue(bu, msg) : null;
          const isResponded = String(obj["Is Responded"]).toLowerCase() === "true";
          const realReply = obj["Last Reply"] || "";
          // MOCK FALLBACK: source export rarely captures real reply text.
          // If responded but no text exists, synthesize a placeholder so
          // the ticker/thread UI always has something to show. Replace
          // this branch with your crawler+replier's real output later.
          const mock = (!realReply && isResponded) ? mockReply(category, i) : null;
          return {
            id: obj["Ticket Id"] || i,
            text: String(msg).trim(),
            bu,
            category,
            issueSub,
            sentiment: obj["Sentiment"] || "Neutral",
            platform: obj["Media Type"] || "Other",
            subMedia: obj["Sub Media Type"] || "",
            status: (obj["Ticket Status"] || "New").trim(),
            created,
            createdRaw: obj["Ticket Created Time"],
            link: obj["Link"] || "",
            user: obj["User Name"] || obj["Screen name"] || "Unknown",
            isResponded,
            lastReply: realReply || (mock ? mock.text : ""),
            lastRepliedBy: obj["Last Replied By"] || (mock ? mock.agent : ""),
            lastReplyDate: obj["Last Reply Date"] || (mock ? obj["Ticket Created Time"] : ""),
            isMockReply: !realReply && !!mock,
            risk: riskFlags(msg),
            topic: obj["Topic/Profile"] || "",
          };
        }).filter((r) => r.created);

        setRows(parsed);
        const dates = parsed.map((r) => r.created).sort((a, b) => a - b);
        if (dates.length) {
          setDateFrom(fmtDateInput(dates[0]));
          setDateTo(fmtDateInput(dates[dates.length - 1]));
        }
      } catch (e) {
        setLoadErr(e.message);
      }
    })();
  }, []);

  const filtered = useMemo(() => {
    if (!rows) return [];
    const from = dateFrom ? new Date(dateFrom + "T00:00:00") : null;
    const to = dateTo ? new Date(dateTo + "T23:59:59") : null;
    return rows.filter((r) => (!from || r.created >= from) && (!to || r.created <= to));
  }, [rows, dateFrom, dateTo]);

  if (loadErr) {
    return <div style={{ padding: 40, fontFamily: "monospace", color: "#c43d3d", whiteSpace: "pre-wrap" }}>Failed to load ticket file:{"\n"}{loadErr}</div>;
  }
  if (!rows) {
    return <div style={{ padding: 60, textAlign: "center", color: "#6b7280", fontFamily: "Inter, sans-serif" }}>Loading 20,000+ tickets…</div>;
  }

  return <Dashboard allRows={rows} data={filtered} dateFrom={dateFrom} dateTo={dateTo} setDateFrom={setDateFrom} setDateTo={setDateTo}
    buFilter={buFilter} setBuFilter={setBuFilter} expandedId={expandedId} setExpandedId={setExpandedId}
    threadItem={threadItem} setThreadItem={setThreadItem} nudged={nudged} setNudged={setNudged} />;
}

/* ============================================================
   THEME
   ============================================================ */
const T = {
  bg: "#faf8f4", card: "#fffefb", border: "#dbe4f3", borderSoft: "#ecebe5",
  ink: "#1c2128", inkDim: "#6b7280", inkFaint: "#9a9690",
  blue: "#2f5fd6", blueSoft: "#eef2fc", blueLine: "#c7d4f0",
  green: "#1f8a5f", greenSoft: "#eaf5ef",
  amber: "#b5790a", amberSoft: "#fbf1e0",
  red: "#c43d3d", redSoft: "#fbeaea", grey: "#8b8680",
};
const CAT_META = {
  complaint: { label: "Complaints", color: T.red, soft: T.redSoft },
  appreciation: { label: "Appreciation", color: T.green, soft: T.greenSoft },
  l1: { label: "L1 queries", color: T.blue, soft: T.blueSoft },
  spam: { label: "Spam", color: T.grey, soft: "#f1efe9" },
};
const STATUS_COLOR = { New: T.blue, "Work In Progress": T.amber, Closed: T.green, Resolved: T.green };

function Dashboard({ allRows, data, dateFrom, dateTo, setDateFrom, setDateTo, buFilter, setBuFilter, expandedId, setExpandedId, threadItem, setThreadItem, nudged, setNudged }) {
  const counts = useMemo(() => {
    const c = { complaint: 0, appreciation: 0, l1: 0, spam: 0 };
    data.forEach((m) => c[m.category]++);
    return c;
  }, [data]);
  const totalSelected = data.length;

  const trend = useMemo(() => {
    const map = {};
    allRows.forEach((r) => {
      const key = r.created.toISOString().slice(0, 10);
      if (!map[key]) map[key] = { day: key, complaint: 0, appreciation: 0, l1: 0, spam: 0 };
      map[key][r.category]++;
    });
    return Object.values(map).sort((a, b) => a.day.localeCompare(b.day));
  }, [allRows]);

  // daily volume restricted to the selected window, for the boxed panel
  const dailyVolume = useMemo(() => {
    const map = {};
    data.forEach((r) => {
      const key = r.created.toISOString().slice(0, 10);
      if (!map[key]) map[key] = { day: key, complaint: 0, appreciation: 0, l1: 0, spam: 0, total: 0 };
      map[key][r.category]++;
      map[key].total++;
    });
    return Object.values(map).sort((a, b) => a.day.localeCompare(b.day));
  }, [data]);

  const repliedTrend = useMemo(() => {
    const map = {};
    data.forEach((r) => {
      const key = r.created.toISOString().slice(0, 10);
      if (!map[key]) map[key] = { day: key, replied: 0, notReplied: 0 };
      if (r.isResponded) map[key].replied++; else map[key].notReplied++;
    });
    return Object.values(map).sort((a, b) => a.day.localeCompare(b.day));
  }, [data]);
  const repliedTotal = data.filter((m) => m.isResponded).length;
  const replyRate = totalSelected ? Math.round((repliedTotal / totalSelected) * 100) : 0;

  const platformBreakdown = useMemo(() => {
    const map = {};
    data.forEach((m) => { map[m.platform] = (map[m.platform] || 0) + 1; });
    return Object.entries(map).map(([k, v]) => ({ platform: k, count: v })).sort((a, b) => b.count - a.count);
  }, [data]);
  const topPlatform = platformBreakdown[0];

  const buBreakdown = useMemo(() => {
    const complaints = data.filter((m) => m.category === "complaint");
    const totalComplaints = complaints.length || 1;
    const map = {};
    complaints.forEach((m) => {
      const bu = m.bu || "Unclassified";
      if (!map[bu]) map[bu] = { bu, complaints: 0, critical: 0 };
      map[bu].complaints++;
      if (m.risk.length > 0) map[bu].critical++;
    });
    return Object.values(map)
      .map((b) => ({ ...b, pct: Math.round((b.complaints / totalComplaints) * 100) }))
      .sort((a, b) => b.pct - a.pct);
  }, [data]);
  const buPctSum = buBreakdown.reduce((a, b) => a + b.pct, 0);

  // Recurring issues, BU-aware: top issue per BU shown as its own group,
  // e.g. Health -> "Annual health checkup related", "Refund related"
  const recurringIssuesByBU = useMemo(() => {
    const src = data.filter((m) => m.category === "complaint" && (!buFilter || (m.bu || "Unclassified") === buFilter));
    const map = {}; // bu -> { sub -> count }
    src.forEach((m) => {
      const bu = m.bu || "Unclassified";
      if (!map[bu]) map[bu] = {};
      map[bu][m.issueSub] = (map[bu][m.issueSub] || 0) + 1;
    });
    return Object.entries(map)
      .map(([bu, subs]) => ({
        bu,
        total: Object.values(subs).reduce((a, b) => a + b, 0),
        issues: Object.entries(subs).map(([sub, count]) => ({ sub, count })).sort((a, b) => b.count - a.count),
      }))
      .sort((a, b) => b.total - a.total);
  }, [data, buFilter]);

  // critical escalations split by status
  const criticalAll = useMemo(() =>
    data.filter((m) => m.category === "complaint" && m.risk.length > 0),
  [data]);
  const criticalByStatus = useMemo(() => {
    const open = criticalAll.filter((m) => m.status === "New");
    const inProgress = criticalAll.filter((m) => m.status === "Work In Progress");
    const closed = criticalAll.filter((m) => m.status === "Closed" || m.status === "Resolved");
    return { total: criticalAll.length, awaiting: open.length, inProgress: inProgress.length, closed: closed.length };
  }, [criticalAll]);
  const criticalQueue = useMemo(() =>
    criticalAll.filter((m) => m.status !== "Closed" && m.status !== "Resolved").sort((a, b) => b.created - a.created).slice(0, 8),
  [criticalAll]);

  const replyFeed = useMemo(() =>
    data.filter((m) => m.isResponded).sort((a, b) => b.created - a.created).slice(0, 60),
  [data]);

  const liveFeed = useMemo(() => [...data].sort((a, b) => b.created - a.created).slice(0, 120), [data]);

  function toggleBu(bu) { setBuFilter((cur) => (cur === bu ? null : bu)); }
  function toggleExpand(id) { setExpandedId((cur) => (cur === id ? null : id)); }

  const fileMinDate = allRows.length ? allRows.reduce((a, r) => (r.created < a ? r.created : a), allRows[0].created) : null;
  const fileMaxDate = allRows.length ? allRows.reduce((a, r) => (r.created > a ? r.created : a), allRows[0].created) : null;

  return (
    <div style={{ background: T.bg, minHeight: "100vh", color: T.ink, fontFamily: "'Inter', system-ui, sans-serif" }}>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Source+Serif+4:wght@500;600&family=JetBrains+Mono:wght@400;500&display=swap');
        * { box-sizing: border-box; }
        ::-webkit-scrollbar { width: 7px; }
        ::-webkit-scrollbar-thumb { background: ${T.border}; border-radius: 5px; }
        .num { font-family: 'Source Serif 4', serif; }
        .mono { font-family: 'JetBrains Mono', monospace; }
        button { font-family: inherit; cursor: pointer; }
        .row:hover { background: ${T.blueSoft}; }
        .clickable:hover { background: ${T.blueSoft}; }
        .focusable:focus-visible { outline: 2px solid ${T.blue}; outline-offset: 1px; }
        input[type=date] { font-family: inherit; }
        @keyframes expandIn { from { opacity:0; max-height:0;} to {opacity:1; max-height:300px;} }
        .expand { animation: expandIn .25s ease both; overflow:hidden; }
        @keyframes tickerScroll { from { transform: translateY(0); } to { transform: translateY(-50%); } }
        .ticker-track { animation: tickerScroll 18s linear infinite; }
        .ticker-track:hover { animation-play-state: paused; }
        @media (prefers-reduced-motion: reduce){ .ticker-track{animation:none;} }
      `}</style>

      <div style={{ maxWidth: 1380, margin: "0 auto", padding: "26px 28px 50px" }}>
        <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", marginBottom: 18, paddingBottom: 16, borderBottom: `1px solid ${T.border}`, flexWrap: "wrap", gap: 14 }}>
          <div>
            <div className="num" style={{ fontSize: 23, fontWeight: 600, letterSpacing: -0.2 }}>PB Social Pulse</div>
            <div style={{ fontSize: 12.5, color: T.inkDim, marginTop: 2 }}>
              {allRows.length.toLocaleString()} total tickets loaded · {totalSelected.toLocaleString()} in selected range
            </div>
          </div>
          <DateFilter dateFrom={dateFrom} dateTo={dateTo} setDateFrom={setDateFrom} setDateTo={setDateTo} min={fileMinDate} max={fileMaxDate} />
        </div>

        <Disclaimer />

        <TrendStrip trend={trend} counts={counts} topPlatform={topPlatform} platformBreakdown={platformBreakdown} />

        {/* Daily volume + Replied-to-mentions (scrolling) with Awaiting/In Progress box beside it */}
        <div style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr", gap: 16, marginTop: 18 }}>
          <DailyVolumeBox data={dailyVolume} />
          <ReplyTickerBox items={replyFeed} repliedTotal={repliedTotal} totalSelected={totalSelected} replyRate={replyRate} criticalStats={criticalByStatus} />
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "380px 1fr", gap: 18, marginTop: 16 }}>
          <Card style={{ padding: 0, overflow: "hidden", height: 820, display: "flex", flexDirection: "column" }}>
            <div style={{ padding: "14px 16px", borderBottom: `1px solid ${T.borderSoft}` }}>
              <div style={{ fontSize: 13.5, fontWeight: 600 }}>Live mention feed</div>
              <div style={{ fontSize: 11.5, color: T.inkDim, marginTop: 1 }}>Click any row to see if — and how — we replied</div>
            </div>
            <div style={{ flex: 1, overflowY: "auto" }}>
              {liveFeed.map((m) => (
                <FeedRow key={m.id} m={m} expanded={expandedId === m.id} onToggle={() => toggleExpand(m.id)} />
              ))}
            </div>
          </Card>

          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div style={{ display: "grid", gridTemplateColumns: "1.1fr 1fr", gap: 16 }}>
              <BUEscalations data={buBreakdown} pctSum={buPctSum} active={buFilter} onSelect={toggleBu} />
              <RecurringIssuesByBU groups={recurringIssuesByBU} buFilter={buFilter} onClear={() => setBuFilter(null)} />
            </div>
            <CriticalEscalationsBox items={criticalQueue} onOpen={setThreadItem} />
            <ReplyFeed items={replyFeed} />
          </div>
        </div>

        {threadItem && (
          <ThreadModal
            m={threadItem}
            onClose={() => setThreadItem(null)}
            nudged={!!nudged[threadItem.id]}
            onNudge={() => setNudged((n) => ({ ...n, [threadItem.id]: true }))}
          />
        )}
      </div>
    </div>
  );
}

function Disclaimer() {
  const [open, setOpen] = useState(false);
  return (
    <div style={{ marginBottom: 16 }}>
      <button className="focusable" onClick={() => setOpen((o) => !o)}
        style={{ display: "flex", alignItems: "center", gap: 7, background: "transparent", border: "none", padding: 0, fontSize: 11.5, color: T.inkFaint }}>
        <Info size={13} /> About the categorisation used on this page {open ? "▲" : "▼"}
      </button>
      {open && (
        <div style={{ marginTop: 8, background: T.card, border: `1px solid ${T.borderSoft}`, borderRadius: 8, padding: "10px 13px", fontSize: 11.5, color: T.inkDim, lineHeight: 1.6 }}>
          Source has no Business Unit or issue-tag column. <strong>BU is inferred from keywords</strong> in the message text, and <strong>recurring issues are tagged per-BU</strong> using a BU-specific keyword vocabulary (e.g. Health → "Annual health checkup related", "Refund related") — treat these as directional, not exact. Sentiment-based category (Complaint/Appreciation/L1/Spam) is derived from the file's Sentiment field plus simple text rules. "Replied" = Is Responded flag from the source file; where the source didn't capture actual reply text, a <strong>placeholder reply is shown (marked "mock")</strong> — swap this for your crawler+replier's real output.
        </div>
      )}
    </div>
  );
}

function DateFilter({ dateFrom, dateTo, setDateFrom, setDateTo, min, max }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10, background: T.card, border: `1px solid ${T.border}`, borderRadius: 10, padding: "8px 12px" }}>
      <Calendar size={14} color={T.blue} />
      <input type="date" value={dateFrom || ""} onChange={(e) => setDateFrom(e.target.value)}
        min={min ? fmtDateInput(min) : undefined} max={max ? fmtDateInput(max) : undefined}
        style={{ border: "none", background: "transparent", fontSize: 12.5, color: T.ink, outline: "none" }} />
      <span style={{ color: T.inkFaint, fontSize: 12 }}>to</span>
      <input type="date" value={dateTo || ""} onChange={(e) => setDateTo(e.target.value)}
        min={min ? fmtDateInput(min) : undefined} max={max ? fmtDateInput(max) : undefined}
        style={{ border: "none", background: "transparent", fontSize: 12.5, color: T.ink, outline: "none" }} />
    </div>
  );
}

function TrendStrip({ trend, counts, topPlatform, platformBreakdown }) {
  const order = ["complaint", "appreciation", "l1", "spam"];
  const labels = { complaint: "Complaints", appreciation: "Appreciation", l1: "L1 queries", spam: "Spam" };
  const totalSelected = Object.values(counts).reduce((a, b) => a + b, 0);

  return (
    <div style={{ display: "grid", gridTemplateColumns: "1.2fr 1fr 1fr 1fr 1fr 1fr", gap: 14 }}>
      <Card style={{ padding: "16px 18px" }}>
        <div style={{ fontSize: 11.5, color: T.inkDim, marginBottom: 6 }}>Total mentions (selected range)</div>
        <div className="num" style={{ fontSize: 32, fontWeight: 600 }}>{totalSelected.toLocaleString()}</div>
        <div style={{ marginTop: 10, height: 46 }}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={trend} margin={{ top: 0, right: 0, left: 0, bottom: 0 }}>
              <defs><linearGradient id="gTotal" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={T.blue} stopOpacity={0.25} /><stop offset="100%" stopColor={T.blue} stopOpacity={0} /></linearGradient></defs>
              <Area type="monotone" dataKey={(d) => d.complaint + d.appreciation + d.l1 + d.spam} stroke={T.blue} strokeWidth={1.8} fill="url(#gTotal)" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </Card>
      {order.map((c) => (
        <Card key={c} style={{ padding: "16px 18px" }}>
          <div style={{ fontSize: 11.5, color: T.inkDim, marginBottom: 6 }}>{labels[c]}</div>
          <div className="num" style={{ fontSize: 24, fontWeight: 600, color: CAT_META[c].color }}>{counts[c].toLocaleString()}</div>
          <div style={{ marginTop: 9, height: 38 }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trend} margin={{ top: 0, right: 0, left: 0, bottom: 0 }}>
                <defs><linearGradient id={`g-${c}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={CAT_META[c].color} stopOpacity={0.22} /><stop offset="100%" stopColor={CAT_META[c].color} stopOpacity={0} /></linearGradient></defs>
                <Area type="monotone" dataKey={c} stroke={CAT_META[c].color} strokeWidth={1.6} fill={`url(#g-${c})`} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>
      ))}
      <Card style={{ padding: "16px 18px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 6 }}>
          <Megaphone size={12} color={T.inkDim} />
          <span style={{ fontSize: 11.5, color: T.inkDim }}>Top platform</span>
        </div>
        <div style={{ display: "flex", alignItems: "baseline", gap: 8, marginBottom: 9 }}>
          <span className="num" style={{ fontSize: 18, fontWeight: 600 }}>{topPlatform?.platform || "—"}</span>
          <span style={{ fontSize: 12, color: T.inkDim }}>{topPlatform?.count?.toLocaleString()}</span>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
          {platformBreakdown.slice(0, 5).map((p) => (
            <div key={p.platform} style={{ display: "grid", gridTemplateColumns: "1fr 32px", gap: 6, alignItems: "center" }}>
              <div style={{ background: T.borderSoft, borderRadius: 4, height: 5, overflow: "hidden" }}>
                <span style={{ display: "block", height: "100%", width: `${(p.count / (topPlatform?.count || 1)) * 100}%`, background: p.platform === topPlatform?.platform ? T.blue : T.inkFaint, borderRadius: 4 }} />
              </div>
              <span className="mono" style={{ fontSize: 10, color: T.inkDim, textAlign: "right" }}>{p.count}</span>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

/* ---- NEW: Daily volume boxed panel ---- */
function DailyVolumeBox({ data }) {
  return (
    <Card>
      <CardHead title="Daily volume" sub="Mentions per day by category, across the selected range" />
      <div style={{ height: 220 }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 6, right: 10, left: -18, bottom: 0 }}>
            <XAxis dataKey="day" tickFormatter={(d) => d.slice(8, 10)} tick={{ fill: T.inkFaint, fontSize: 11 }} axisLine={{ stroke: T.borderSoft }} tickLine={false} />
            <Tooltip contentStyle={{ background: T.card, border: `1px solid ${T.border}`, borderRadius: 8, fontSize: 12 }} labelFormatter={(d) => d} />
            <Line type="monotone" dataKey="complaint" stroke={T.red} strokeWidth={2} dot={false} name="Complaints" />
            <Line type="monotone" dataKey="appreciation" stroke={T.green} strokeWidth={2} dot={false} name="Appreciation" />
            <Line type="monotone" dataKey="l1" stroke={T.blue} strokeWidth={2} dot={false} name="L1 queries" />
            <Line type="monotone" dataKey="spam" stroke={T.grey} strokeWidth={1.5} strokeDasharray="3 3" dot={false} name="Spam" />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div style={{ display: "flex", gap: 14, marginTop: 8, flexWrap: "wrap" }}>
        {[["Complaints", T.red], ["Appreciation", T.green], ["L1 queries", T.blue], ["Spam", T.grey]].map(([l, c]) => (
          <span key={l} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 11, color: T.inkDim }}>
            <span style={{ width: 8, height: 8, borderRadius: 8, background: c }} />{l}
          </span>
        ))}
      </div>
    </Card>
  );
}

/* ---- NEW: Replied-to mentions as a scrolling news-ticker feed,
   with Awaiting + In Progress counts boxed beside it ---- */
function ReplyTickerBox({ items, repliedTotal, totalSelected, replyRate, criticalStats }) {
  return (
    <Card style={{ padding: 0, overflow: "hidden", display: "flex", flexDirection: "column" }}>
      <div style={{ padding: "14px 18px 12px", borderBottom: `1px solid ${T.borderSoft}` }}>
        <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between" }}>
          <div>
            <div style={{ fontSize: 13.5, fontWeight: 600 }}>Replied-to mentions</div>
            <div style={{ fontSize: 11.5, color: T.inkDim, marginTop: 1 }}>Live ticker · most recent replies</div>
          </div>
          <div style={{ textAlign: "right" }}>
            <span className="num" style={{ fontSize: 20, fontWeight: 700, color: T.green }}>{replyRate}%</span>
            <div style={{ fontSize: 10.5, color: T.inkFaint }}>{repliedTotal} of {totalSelected}</div>
          </div>
        </div>
      </div>

      {/* scrolling ticker */}
      <div style={{ height: 168, overflow: "hidden", position: "relative" }}>
        {items.length === 0 ? (
          <div style={{ padding: 20, textAlign: "center", color: T.inkFaint, fontSize: 12.5 }}>No replies logged in this range.</div>
        ) : (
          <div className="ticker-track">
            {[...items.slice(0, 20), ...items.slice(0, 20)].map((m, i) => (
              <div key={i} style={{ display: "flex", gap: 8, alignItems: "baseline", padding: "7px 18px", borderBottom: `1px solid ${T.borderSoft}` }}>
                <span style={{ width: 5, height: 5, borderRadius: 5, background: T.green, flexShrink: 0, marginTop: 5 }} />
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div style={{ fontSize: 10.5, color: T.inkFaint, display: "flex", alignItems: "center", gap: 5 }}>
                    {m.lastRepliedBy || "Agent"} · {m.lastReplyDate || m.createdRaw}
                    {m.isMockReply && <span style={{ fontSize: 9, color: T.amber, background: T.amberSoft, padding: "0px 5px", borderRadius: 3, fontWeight: 700 }}>MOCK</span>}
                  </div>
                  <div style={{ fontSize: 12, color: T.ink, lineHeight: 1.35, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{m.lastReply || "(reply not captured) — " + m.text}</div>
                </div>
              </div>
            ))}
          </div>
        )}
        <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 14, background: `linear-gradient(${T.card}, transparent)`, pointerEvents: "none" }} />
        <div style={{ position: "absolute", bottom: 0, left: 0, right: 0, height: 14, background: `linear-gradient(transparent, ${T.card})`, pointerEvents: "none" }} />
      </div>

      {/* Awaiting + In Progress, side by side */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, padding: "14px 18px", borderTop: `1px solid ${T.borderSoft}` }}>
        <MiniStat icon={Hourglass} label="Awaiting" value={criticalStats.awaiting} color={T.red} bg={T.redSoft} />
        <MiniStat icon={Loader} label="In Progress" value={criticalStats.inProgress} color={T.amber} bg={T.amberSoft} />
      </div>
    </Card>
  );
}

function FeedRow({ m, expanded, onToggle }) {
  const meta = CAT_META[m.category];
  return (
    <div style={{ borderBottom: `1px solid ${T.borderSoft}` }}>
      <button className="row focusable" onClick={onToggle}
        style={{ display: "flex", gap: 10, width: "100%", textAlign: "left", background: "transparent", border: "none", padding: "11px 16px" }}>
        <span style={{ width: 7, height: 7, borderRadius: 7, background: meta.color, marginTop: 5, flexShrink: 0 }} />
        <div style={{ minWidth: 0, flex: 1 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 7, marginBottom: 3, flexWrap: "wrap" }}>
            <span style={{ fontSize: 11, fontWeight: 600, color: meta.color }}>{meta.label}</span>
            {m.issueSub && <span style={{ fontSize: 11, color: T.inkDim }}>· {m.bu} · {m.issueSub}</span>}
            {m.risk.length > 0 && <span style={{ fontSize: 10, fontWeight: 700, color: T.red, background: T.redSoft, padding: "1px 6px", borderRadius: 4 }}>RISK</span>}
            {m.isResponded && <span style={{ fontSize: 10, fontWeight: 600, color: T.green, background: T.greenSoft, padding: "1px 6px", borderRadius: 4 }}>Replied</span>}
            <span style={{ marginLeft: "auto", fontSize: 10.5, color: T.inkFaint, display: "flex", alignItems: "center", gap: 4 }} className="mono">
              {m.created.toLocaleDateString("en-IN", { day: "2-digit", month: "short" })}
              <ChevronDown size={12} style={{ transform: expanded ? "rotate(180deg)" : "none", transition: "transform .15s" }} />
            </span>
          </div>
          <div style={{ fontSize: 12.5, color: T.ink, lineHeight: 1.4, display: expanded ? "block" : "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>{m.text || "(no message text)"}</div>
          <div style={{ fontSize: 10.5, color: T.inkFaint, marginTop: 3 }}>{m.platform}{m.subMedia ? ` · ${m.subMedia}` : ""} · {m.user}</div>
        </div>
      </button>
      {expanded && (
        <div className="expand" style={{ padding: "0 16px 14px 33px" }}>
          {m.isResponded && m.lastReply ? (
            <div style={{ background: T.greenSoft, border: `1px solid ${T.green}33`, borderRadius: 9, padding: "10px 12px" }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: T.green, marginBottom: 4 }}>
                Replied {m.lastRepliedBy ? `by ${m.lastRepliedBy}` : ""} {m.lastReplyDate ? `· ${m.lastReplyDate}` : ""}
              </div>
              <div style={{ fontSize: 12.5, color: T.ink, lineHeight: 1.5 }}>{m.lastReply}</div>
            </div>
          ) : m.isResponded ? (
            <div style={{ fontSize: 12, color: T.inkDim, fontStyle: "italic" }}>Marked as responded — reply text not captured in export.</div>
          ) : (
            <div style={{ background: T.amberSoft, border: `1px solid ${T.amber}33`, borderRadius: 9, padding: "9px 12px", fontSize: 12, color: T.amber, fontWeight: 600 }}>
              No reply sent yet · status: {m.status}
            </div>
          )}
          {m.link && <a href={m.link} target="_blank" rel="noreferrer" style={{ display: "inline-block", marginTop: 7, fontSize: 11, color: T.blue }}>View original →</a>}
        </div>
      )}
    </div>
  );
}

function BUEscalations({ data, pctSum, active, onSelect }) {
  return (
    <Card>
      <CardHead title="Escalations by BU — selected range" sub={`Share of complaints (keyword-inferred) · totals ${pctSum}%`} />
      <div style={{ display: "flex", flexDirection: "column", gap: 2, maxHeight: 230, overflowY: "auto" }}>
        {data.map((b) => {
          const isActive = active === b.bu;
          return (
            <button key={b.bu} className="clickable focusable" onClick={() => onSelect(b.bu)}
              style={{ display: "grid", gridTemplateColumns: "88px 1fr 50px", gap: 10, alignItems: "center", padding: "8px 6px", borderRadius: 8, border: "none", background: isActive ? T.blueSoft : "transparent", textAlign: "left", outline: isActive ? `1px solid ${T.blueLine}` : "none" }}>
              <span style={{ fontSize: 12.5, fontWeight: isActive ? 700 : 500, color: isActive ? T.blue : T.ink }}>{b.bu}</span>
              <div style={{ background: T.borderSoft, borderRadius: 5, height: 8, overflow: "hidden" }}>
                <span style={{ display: "block", height: "100%", width: `${b.pct}%`, background: b.pct > 25 ? T.red : b.pct > 15 ? T.amber : T.blue, borderRadius: 5 }} />
              </div>
              <span style={{ display: "flex", alignItems: "center", justifyContent: "flex-end", gap: 5 }}>
                <span className="num" style={{ fontSize: 14, fontWeight: 600 }}>{b.pct}%</span>
                {b.critical > 0 && <span style={{ width: 6, height: 6, borderRadius: 6, background: T.red }} title={`${b.critical} risk`} />}
              </span>
            </button>
          );
        })}
      </div>
      <div style={{ marginTop: 10, fontSize: 11, color: T.inkFaint }}>Click a BU to filter recurring issues →</div>
    </Card>
  );
}

function RecurringIssuesByBU({ groups, buFilter, onClear }) {
  return (
    <Card>
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", marginBottom: 13 }}>
        <div>
          <div style={{ fontSize: 13.5, fontWeight: 600 }}>Recurring issues</div>
          <div style={{ fontSize: 11.5, color: T.inkDim, marginTop: 2 }}>{buFilter ? `${buFilter} — by issue type` : "By BU · specific issue breakdown"}</div>
        </div>
        {buFilter && <button className="focusable" onClick={onClear} style={{ fontSize: 11, color: T.blue, background: T.blueSoft, border: `1px solid ${T.blueLine}`, borderRadius: 6, padding: "3px 8px" }}>Clear</button>}
      </div>
      {groups.length === 0 ? (
        <div style={{ padding: "20px 4px", color: T.inkFaint, fontSize: 12.5, textAlign: "center" }}>No complaint data for this selection.</div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 16, maxHeight: 320, overflowY: "auto" }}>
          {groups.slice(0, buFilter ? 1 : 4).map((g) => {
            const max = Math.max(...g.issues.map((i) => i.count), 1);
            return (
              <div key={g.bu}>
                <div style={{ fontSize: 12, fontWeight: 700, color: T.ink, marginBottom: 7, display: "flex", justifyContent: "space-between" }}>
                  <span>{g.bu}</span>
                  <span className="num" style={{ color: T.inkDim, fontWeight: 600 }}>{g.total}</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 7 }}>
                  {g.issues.slice(0, buFilter ? 8 : 3).map((iss, idx) => (
                    <div key={iss.sub}>
                      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 3 }}>
                        <span style={{ fontSize: 11.5, color: T.inkDim }}>{iss.sub}</span>
                        <span className="num" style={{ fontSize: 11.5, fontWeight: 600, color: T.inkFaint }}>{iss.count}</span>
                      </div>
                      <div style={{ background: T.borderSoft, borderRadius: 5, height: 5, overflow: "hidden" }}>
                        <span style={{ display: "block", height: "100%", width: `${(iss.count / max) * 100}%`, background: idx === 0 ? T.red : T.blue, borderRadius: 5 }} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}

/* ---- Critical escalations: simplified list, click to open full thread ---- */
function CriticalEscalationsBox({ items, onOpen }) {
  return (
    <Card>
      <CardHead title="Critical escalations awaiting action" sub={`${items.length} cases with risk signals · click a case to open the thread`} />
      {items.length === 0 ? (
        <div style={{ padding: "20px 8px", textAlign: "center", color: T.inkFaint, fontSize: 12.5 }}>No open critical escalations in this range.</div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column" }}>
          {items.map((m) => (
            <button key={m.id} className="row focusable" onClick={() => onOpen(m)}
              style={{ display: "grid", gridTemplateColumns: "1fr auto", gap: 12, alignItems: "center", padding: "10px 6px", borderBottom: `1px solid ${T.borderSoft}`, background: "transparent", border: "none", textAlign: "left", width: "100%" }}>
              <div style={{ minWidth: 0 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 3, flexWrap: "wrap" }}>
                  <span style={{ fontSize: 10.5, fontWeight: 700, color: m.status === "New" ? T.red : T.amber, background: m.status === "New" ? T.redSoft : T.amberSoft, padding: "1.5px 7px", borderRadius: 4 }}>{m.status === "New" ? "AWAITING" : "IN PROGRESS"}</span>
                  <span style={{ fontSize: 12, fontWeight: 600 }}>{m.bu || "Unclassified"}</span>
                  {m.issueSub && <span style={{ fontSize: 11, color: T.inkFaint }}>· {m.issueSub}</span>}
                  <span style={{ fontSize: 10.5, color: T.inkFaint, marginLeft: "auto", display: "flex", alignItems: "center", gap: 3 }}><Clock size={10} />{m.created.toLocaleDateString("en-IN", { day: "2-digit", month: "short" })}</span>
                </div>
                <div style={{ fontSize: 12.5, color: T.ink, lineHeight: 1.4, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{m.text}</div>
              </div>
              <ChevronRight size={15} color={T.inkFaint} style={{ flexShrink: 0 }} />
            </button>
          ))}
        </div>
      )}
    </Card>
  );
}

/* ---- Thread modal: mention + reply (left), BU / Issue / Sentiment (right column), Nudge button ---- */
function ThreadModal({ m, onClose, nudged, onNudge }) {
  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(28,33,40,0.45)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 50, padding: 20 }}
      onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}
        style={{ background: T.card, border: `1px solid ${T.border}`, borderRadius: 14, maxWidth: 800, width: "100%", maxHeight: "85vh", overflow: "hidden", display: "flex", flexDirection: "column" }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "16px 20px", borderBottom: `1px solid ${T.borderSoft}` }}>
          <div>
            <div style={{ fontSize: 14.5, fontWeight: 600 }}>Escalation thread</div>
            <div style={{ fontSize: 11.5, color: T.inkDim, marginTop: 1 }}>{m.platform}{m.subMedia ? ` · ${m.subMedia}` : ""} · {m.user} · {m.created.toLocaleString("en-IN")}</div>
          </div>
          <button className="focusable" onClick={onClose} style={{ background: "transparent", border: "none", color: T.inkFaint, padding: 6 }}><X size={18} /></button>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 230px", flex: 1, overflow: "hidden" }}>
          {/* left: thread */}
          <div style={{ padding: "18px 20px", overflowY: "auto", borderRight: `1px solid ${T.borderSoft}` }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: T.inkFaint, textTransform: "uppercase", letterSpacing: 0.4, marginBottom: 8 }}>Original mention</div>
            <div style={{ background: T.borderSoft, borderRadius: 10, padding: "12px 14px", fontSize: 13, lineHeight: 1.55, marginBottom: 16 }}>{m.text}</div>

            <div style={{ fontSize: 11, fontWeight: 700, color: T.inkFaint, textTransform: "uppercase", letterSpacing: 0.4, marginBottom: 8 }}>What we replied</div>
            {m.isResponded && m.lastReply ? (
              <div style={{ background: T.greenSoft, border: `1px solid ${T.green}33`, borderRadius: 10, padding: "12px 14px" }}>
                <div style={{ fontSize: 11, fontWeight: 700, color: T.green, marginBottom: 5, display: "flex", alignItems: "center", gap: 6 }}>
                  {m.lastRepliedBy ? `${m.lastRepliedBy}` : "Agent"} {m.lastReplyDate ? `· ${m.lastReplyDate}` : ""}
                  {m.isMockReply && <span style={{ fontSize: 9.5, color: T.amber, background: T.amberSoft, padding: "1px 6px", borderRadius: 4, fontWeight: 700 }}>MOCK REPLY — placeholder for crawler integration</span>}
                </div>
                <div style={{ fontSize: 13, color: T.ink, lineHeight: 1.55 }}>{m.lastReply}</div>
              </div>
            ) : m.isResponded ? (
              <div style={{ fontSize: 12.5, color: T.inkDim, fontStyle: "italic" }}>Marked as responded — reply text wasn't captured in this export.</div>
            ) : (
              <div style={{ background: T.redSoft, border: `1px solid ${T.red}33`, borderRadius: 10, padding: "12px 14px", fontSize: 13, color: T.red, fontWeight: 600 }}>
                No reply sent yet · status: {m.status}
              </div>
            )}

            {m.link && <a href={m.link} target="_blank" rel="noreferrer" style={{ display: "inline-block", marginTop: 16, fontSize: 12, color: T.blue }}>View original post →</a>}
          </div>

          {/* right: identified fields */}
          <div style={{ padding: "18px 18px", overflowY: "auto", display: "flex", flexDirection: "column", gap: 16 }}>
            <FieldBlock label="Identified BU" value={m.bu || "Unclassified"} />
            <FieldBlock label="Issue category" value={m.issueSub || "Uncategorised"} />
            <FieldBlock label="Sentiment analysis" value={m.sentiment} color={m.sentiment === "Negative" ? T.red : m.sentiment === "Positive" ? T.green : T.inkDim} />
            {m.risk.length > 0 && (
              <div>
                <div style={{ fontSize: 10.5, color: T.inkFaint, textTransform: "uppercase", letterSpacing: 0.4, marginBottom: 5 }}>Risk signals</div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 5 }}>
                  {m.risk.map((r) => <span key={r} style={{ fontSize: 10.5, color: T.red, background: T.redSoft, padding: "2px 7px", borderRadius: 5 }}>{r}</span>)}
                </div>
              </div>
            )}
            <FieldBlock label="Status" value={m.status} color={STATUS_COLOR[m.status] || T.inkDim} />
          </div>
        </div>

        <div style={{ padding: "14px 20px", borderTop: `1px solid ${T.borderSoft}`, display: "flex", justifyContent: "flex-end" }}>
          <button className="focusable" onClick={onNudge} disabled={nudged}
            style={{ display: "flex", alignItems: "center", gap: 7, padding: "10px 16px", borderRadius: 9, fontSize: 13, fontWeight: 600, border: `1px solid ${nudged ? T.green : T.blueLine}`, background: nudged ? T.greenSoft : T.blueSoft, color: nudged ? T.green : T.blue }}>
            {nudged ? <><CheckCircle2 size={15} /> Nudged</> : <><Send size={14} /> Nudge owner</>}
          </button>
        </div>
      </div>
    </div>
  );
}

function FieldBlock({ label, value, color }) {
  return (
    <div>
      <div style={{ fontSize: 10.5, color: T.inkFaint, textTransform: "uppercase", letterSpacing: 0.4, marginBottom: 4 }}>{label}</div>
      <div style={{ fontSize: 13.5, fontWeight: 600, color: color || T.ink }}>{value}</div>
    </div>
  );
}

function MiniStat({ icon: Icon, label, value, color, bg }) {
  return (
    <div style={{ background: bg, borderRadius: 9, padding: "10px 12px", textAlign: "center" }}>
      <Icon size={14} color={color} style={{ marginBottom: 4 }} />
      <div className="num" style={{ fontSize: 20, fontWeight: 700, color }}>{value}</div>
      <div style={{ fontSize: 10.5, color: T.inkDim, marginTop: 1 }}>{label}</div>
    </div>
  );
}

function ReplyFeed({ items }) {
  return (
    <Card style={{ maxHeight: 280, overflowY: "auto" }}>
      <CardHead title="Reply feed" sub={`${items.length} replied tickets in range · most recent first`} />
      {items.length === 0 ? (
        <div style={{ padding: "20px 4px", textAlign: "center", color: T.inkFaint, fontSize: 12.5 }}>No replies logged in this range.</div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 9 }}>
          {items.slice(0, 15).map((m) => (
            <div key={m.id} style={{ borderBottom: `1px solid ${T.borderSoft}`, paddingBottom: 8 }}>
              <div style={{ fontSize: 11.5, color: T.inkFaint, marginBottom: 2 }}>{m.lastRepliedBy || "Agent"} · {m.lastReplyDate || m.createdRaw}</div>
              <div style={{ fontSize: 12, color: T.ink, lineHeight: 1.4, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{m.lastReply || "(reply not captured)"}</div>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

function Card({ children, style }) {
  return <div style={{ background: T.card, border: `1px solid ${T.border}`, borderRadius: 12, padding: 18, ...style }}>{children}</div>;
}
function CardHead({ title, sub }) {
  return (
    <div style={{ marginBottom: 13 }}>
      <div style={{ fontSize: 13.5, fontWeight: 600 }}>{title}</div>
      {sub && <div style={{ fontSize: 11.5, color: T.inkDim, marginTop: 2 }}>{sub}</div>}
    </div>
  );
}
