import { caseSla } from "@/mock";
import type { CaseRow } from "@/types";

const RISK = /\b(irdai|irda|ombudsman|consumer court|legal|lawyer|police|fraud|defamation|tweet|viral)\b/i;

export type AlertKind = "sla" | "critical" | "regulatory" | "viral";
export type Alert = { id: string; kind: AlertKind; title: string; detail: string };

/** Derive an at-risk worklist from real cases + (mock) SLA + content signals. */
export function buildAlerts(cases: CaseRow[]): Alert[] {
  const out: Alert[] = [];
  for (const c of cases) {
    const who = c.author_name || c.author_handle;
    const sla = caseSla(c);
    if (sla.open && (sla.breached || (sla.dueInMins ?? 9999) < 60)) {
      out.push({
        id: c.id,
        kind: "sla",
        title: sla.breached ? "SLA breached" : "SLA due soon",
        detail: `${who} · ${c.priority_band ?? "—"}`,
      });
      continue;
    }
    if (RISK.test(c.content)) {
      out.push({ id: c.id, kind: "regulatory", title: "Regulatory / legal mention", detail: c.content.slice(0, 84) });
      continue;
    }
    if (c.priority_band === "CRITICAL" && c.outcome !== "rca_complete" && c.outcome !== "replied") {
      out.push({ id: c.id, kind: "critical", title: "Critical complaint open", detail: `${who} · score ${c.priority_score ?? "—"}` });
    }
  }
  return out.slice(0, 12);
}
