"""RCA agent: an autonomous tool-calling loop over case sources + the CRT Playbook SOP.

Given a lead_id, the LLM decides which background sources to fetch (call/email/chat/insurer
summaries, open tickets, ticket logs) and retrieves the SOP, accumulating evidence with stable
``source_ref`` strings. It then writes a formal, plain-language RCA. Two things keep it honest:

* a code-level grounding critic drops any gap that doesn't cite a source that was actually
  fetched — so only evidenced gaps survive; and
* every cited ref is expanded into a human-readable :class:`RcaEvidence` citation (date, channel,
  ticket id, call id, …) built deterministically from the real source data — never authored by
  the model — so each claim shows its ground-truth evidence.

Requires OPENAI_API_KEY.
"""
from __future__ import annotations

import json
from datetime import datetime

from pydantic import BaseModel

from . import llm, sop, sources
from .config import settings
from .schemas import RcaActionItems, RcaEvent, RcaEvidence, RcaGap, RcaResult

# ── tool specs (OpenAI function-calling) ─────────────────────────────────── #
_TOOLS = [
    {"type": "function", "function": {"name": "get_lead_summary",
        "description": "Phone-call summaries for this lead (purpose, conclusion, agent/customer to-dos per call).",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
    {"type": "function", "function": {"name": "get_email_summary",
        "description": "Email-thread history summaries (problem area, key takeaways, action items).",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
    {"type": "function", "function": {"name": "get_chat_summary",
        "description": "Chat interaction summaries.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
    {"type": "function", "function": {"name": "get_insurer_comments",
        "description": "Summarized comments/updates from the insurer.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
    {"type": "function", "function": {"name": "get_open_tickets",
        "description": "Open tickets for this lead (issue/sub-issue, status, insurer, ticket ids).",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
    {"type": "function", "function": {"name": "get_ticket_logs",
        "description": "Full event log for one ticket (status changes, assignments, escalations, recorded RCA).",
        "parameters": {"type": "object",
                       "properties": {"ticket_id": {"type": "string", "description": "TicketId from get_open_tickets"}},
                       "required": ["ticket_id"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "retrieve_sop",
        "description": "Relevant CRT Playbook SOP / escalation-matrix rows for the issue and insurer.",
        "parameters": {"type": "object",
                       "properties": {"issue_type": {"type": "string"}, "sub_issue_type": {"type": "string"},
                                      "insurer": {"type": "string"}},
                       "required": ["issue_type", "sub_issue_type", "insurer"], "additionalProperties": False}}},
]


# ── evidence helpers ─────────────────────────────────────────────────────── #
def _human_dt(value) -> str:
    """Best-effort ``'DD Mon YYYY, HH:MM'`` from an ISO-ish timestamp; falls back to the raw string."""
    if not value:
        return ""
    s = str(value).strip()
    try:
        return datetime.strptime(s[:16], "%Y-%m-%dT%H:%M").strftime("%d %b %Y, %H:%M")
    except ValueError:
        pass
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").strftime("%d %b %Y")
    except ValueError:
        return s


def _ev(ref: str, source: str, cited_as: str, detail: str = "") -> dict[str, RcaEvidence]:
    """A one-entry catalog fragment mapping a ref to its human-readable citation."""
    return {ref: RcaEvidence(ref=ref, source=source, cited_as=cited_as, detail=(detail or "").strip()[:280])}


# ── result formatters: (text_for_llm, {ref: RcaEvidence}) ─────────────────── #
# The text (with [ref] tokens) is what the LLM reads and cites; the catalog fragment maps each
# ref to a human-readable citation derived from the same source data.
def _fmt_lead(data: dict):
    cat, lines = {}, []
    for c in data.get("response") or []:
        cid = c.get("call_data_id")
        ref = f"lead_summary:call:{cid}"
        p = c.get("parameters", {})
        summary = p.get("SHORT_SUMMARY") or p.get("SUMMARY") or p.get("PURPOSE", "")
        when = _human_dt(c.get("call_date", ""))
        cited = f"Phone call (Call ID {cid})" + (f" — {when}" if when else "")
        cat.update(_ev(ref, "Phone call", cited, summary))
        lines.append(f"[{ref}] {c.get('call_date', '')}: {summary}")
    return ("\n".join(lines) or "No call summaries.", cat)


def _fmt_history(data: dict, key: str, prefix: str):
    source = "Email" if prefix == "email" else "Chat"
    cat, lines = {}, []
    for e in data.get(key) or []:
        sent = e.get("sentAt") or ""
        ref = f"{prefix}:{sent[:16]}"
        summary = e.get("summary", "")
        problem = e.get("problem_area") or ""
        cited = f"{source} — {_human_dt(sent)}" if sent else source
        cat.update(_ev(ref, source, cited, f"{summary} {problem}"))
        lines.append(f"[{ref}] {summary} {problem}".strip())
    return ("\n".join(lines) or f"No {prefix} history.", cat)


def _fmt_insurer(data: dict):
    cat, lines = {}, []
    for e in data.get("insurer_comments_summary_history") or []:
        sent = e.get("sentAt") or ""
        ref = f"insurer:{sent[:16]}"
        comment = e.get("insurer_comments", "")
        cited = f"Insurer note — {_human_dt(sent)}" if sent else "Insurer note"
        cat.update(_ev(ref, "Insurer note", cited, comment))
        lines.append(f"[{ref}] {comment}")
    return ("\n".join(lines) or "No insurer comments.", cat)


def _fmt_tickets(data: dict):
    cat, lines = {}, []
    for t in data.get("Data") or []:
        details_id = t.get("TicketDetailsID")
        ticket_id = t.get("TicketId")
        ref = f"ticket:{details_id}"
        cited = f"Ticket {details_id} (Ticket ID {ticket_id})"
        detail = (f"{t.get('IssueName')} / {t.get('SubIssueName')}; status {t.get('Status')}; "
                  f"insurer {t.get('SupplierName')}")
        cat.update(_ev(ref, "Ticket", cited, detail))
        lines.append(
            f"[{ref}] ticketId={ticket_id} issue={t.get('IssueName')}/{t.get('SubIssueName')} "
            f"status={t.get('Status')} insurer={t.get('SupplierName')} ptBreached={t.get('PTBreached')}"
        )
    return ("\n".join(lines) or "No open tickets.", cat)


_LOG_KEEP = {"Status", "Sub Status", "Issue Type", "SubIssue Type", "RootCause", "RCA",
             "Escalation", "Assignment", "Likely Escalation Flag", "New Ticket"}


def _fmt_logs(data: dict, ticket_id):
    cat, lines = {}, []
    for i, e in enumerate(data.get("Data") or []):
        field = e.get("FieldName") or e.get("LogType")
        if field not in _LOG_KEEP:
            continue
        ref = f"ticket_log:{ticket_id}:{i}"
        when = _human_dt(e.get("CreatedOnDt", ""))
        value = e.get("NewValue") or ""
        cited = f"Ticket log — Ticket ID {ticket_id}" + (f", {when}" if when else "") + f" ({field})"
        cat.update(_ev(ref, "Ticket log", cited, f"{field}: {value}"))
        lines.append(f"[{ref}] {e.get('CreatedOnDt', '')} {field}: {value[:600]}")
    if not lines:
        ref = f"ticket_log:{ticket_id}"
        cat.update(_ev(ref, "Ticket log", f"Ticket log — Ticket ID {ticket_id}",
                       "Log retrieved; no notable entries."))
        lines.append(f"[{ref}] (log retrieved; no notable entries)")
    return ("\n".join(lines), cat)


def _fmt_sop(data: dict):
    cat, lines = {}, []
    if not data.get("available"):
        return ("CRT Playbook SOP not available.", cat)
    for sheet, rows in (data.get("matched") or {}).items():
        ref = f"sop:{sheet}"
        cat.update(_ev(ref, "SOP", f"CRT Playbook — {sheet}",
                       "Relevant playbook rows for the issue and insurer."))
        lines.append(f"[{ref}] {sheet}:")
        for cells in rows[:8]:
            lines.append("  - " + " | ".join(cells))
    return ("\n".join(lines) or "No matching SOP rows.", cat)


def _dispatch(lead_id, name: str, args: dict):
    if name == "get_lead_summary":
        return _fmt_lead(sources.get_lead_summary(lead_id))
    if name == "get_email_summary":
        return _fmt_history(sources.get_email_summary(lead_id), "email_summary_history", "email")
    if name == "get_chat_summary":
        return _fmt_history(sources.get_chat_summary(lead_id), "chat_summary_history", "chat")
    if name == "get_insurer_comments":
        return _fmt_insurer(sources.get_insurer_comments(lead_id))
    if name == "get_open_tickets":
        return _fmt_tickets(sources.get_open_tickets(lead_id))
    if name == "get_ticket_logs":
        tid = args.get("ticket_id", "")
        return _fmt_logs(sources.get_ticket_logs(tid), tid)
    if name == "retrieve_sop":
        return _fmt_sop(sop.retrieve_sop(args.get("issue_type"), args.get("sub_issue_type"), args.get("insurer")))
    return (f"unknown tool: {name}", {})


SYSTEM_PROMPT = """You are a senior customer-grievance Root Cause Analysis (RCA) analyst at \
PolicyBazaar, an insurance aggregator. You prepare formal RCA notes that are read by operations \
leaders, the business-development / insurer-relations team, and quality auditors — most of whom are \
not technical. Your writing must be clear, professional, and easy to follow.

You work in two stages:

1) INVESTIGATE — call the available tools to gather the full background for this customer case \
(lead). Typically you should read the open tickets, then the ticket log(s) for the relevant ticket \
id(s), the phone-call / email / chat summaries, the insurer comments, and retrieve the CRT Playbook \
SOP for the issue and insurer. Decide which tools you need; stop calling tools once you can explain \
what happened and why.

2) WRITE — produce a grounded, formal RCA.

How to write (important):
- Use plain, formal business English in complete sentences. Avoid jargon, internal codes, and \
abbreviations in the narrative; if a technical term is unavoidable, explain it briefly.
- Be specific and factual. When you state something, name the real-world evidence in the sentence \
itself — the date, the channel (email, chat, phone call), the ticket number, the call id, the claim \
number, or the policy number — so any reader can see exactly what it is based on. For example: \
"On 27 May 2026, the support agent replied by email explaining that the cashless claim was rejected \
for non-disclosure of hypertension."
- Tell the story in chronological order, the way a customer-care manager would explain it.
- Describe the customer impact and what the customer was asking for.
- For every gap, explain three things: what should have happened (refer to the SOP where you \
retrieved it), what actually happened, and how it affected the customer.
- Do not invent facts, dates, numbers, or gaps. If the evidence does not show it, do not claim it.

GROUNDING (mandatory): the tool results contain bracketed reference tokens such as \
[email:2026-05-27T13:05], [ticket_log:35729118:1], [ticket:PB62761284], and [sop:Claims SOP]. For \
every event and every identified gap, list in its source_refs the exact bracketed tokens it is based \
on — use the token strings exactly. Keep these tokens OUT of the readable text; the prose names the \
evidence naturally (dates, channel, ticket number) while the tokens live only in source_refs. A gap \
with no valid token is discarded, so cite carefully.

Group recommended actions into product, process, bd_team (insurer / BD coordination), and \
communications, and make each action specific and actionable."""


# ── lean LLM-facing synthesis schema ─────────────────────────────────────── #
# The model fills these (prose + source_refs only). Human-readable evidence is attached in code
# afterwards from the deterministic catalog, so it is never model-authored.
class _DraftEvent(BaseModel):
    date: str | None
    description: str
    source_refs: list[str]


class _DraftGap(BaseModel):
    category: str
    title: str
    detail: str
    source_refs: list[str]


class _RcaDraft(BaseModel):
    case_summary: str
    events: list[_DraftEvent]
    identified_gaps: list[_DraftGap]
    action_items: RcaActionItems
    current_standing: str
    root_cause: str
    confidence: float


def _synthesize(messages: list, valid_refs: set[str]) -> _RcaDraft:
    ref_list = ", ".join(sorted(valid_refs)) or "(none)"
    instruction = (
        "Now write the final RCA as the structured output, for a non-technical business reader, in "
        "clear and formal plain English.\n\n"
        "Fields:\n"
        "- case_summary: 3 to 5 short sentences explaining what the case is about, what the customer "
        "is unhappy about, and where it currently stands.\n"
        "- events: the key facts in chronological order. For each event, set 'date' and write one or "
        "two plain sentences that name the channel (email, chat, phone call) and any ticket number, "
        "call id, claim number, or policy number involved.\n"
        "- identified_gaps: only gaps the evidence supports. For each, give a short, plain-language "
        "'title' and a formal 'detail' that states what should have happened (refer to the SOP where "
        "you retrieved it), what actually happened, and how it affected the customer.\n"
        "- root_cause: one clear, formal paragraph naming the primary cause and any contributing "
        "factors.\n"
        "- current_standing: one sentence on the present status.\n"
        "- action_items: specific, actionable steps grouped under product, process, bd_team, and "
        "communications.\n\n"
        f"You may cite ONLY these reference tokens, using the exact strings, in source_refs: {ref_list}.\n"
        "Every event MUST list the token(s) it is based on, and every identified_gap MUST include at "
        "least one of these tokens — gaps with no valid token are discarded. Do NOT write these tokens "
        "in the readable text (case_summary, descriptions, details, root_cause); keep the prose clean "
        "and name the evidence naturally (for example, 'in an email on 27 May 2026'). Do not invent any "
        "fact, date, number, or gap that the evidence does not support."
    )
    completion = llm.get_client().chat.completions.parse(
        model=settings.openai_rca_model,
        messages=messages + [{"role": "user", "content": instruction}],
        response_format=_RcaDraft,
        temperature=0,
    )
    draft = completion.choices[0].message.parsed
    if draft is None:
        raise RuntimeError("RCA synthesis returned no structured result")
    return draft


def _to_result(draft: _RcaDraft, issue_type, sub_issue_type, insurer) -> RcaResult:
    """Map the lean LLM draft onto the stored RcaResult (issue fields set from ticket ground truth)."""
    return RcaResult(
        issue_type=issue_type,
        sub_issue_type=sub_issue_type,
        insurer=insurer,
        case_summary=draft.case_summary,
        events=[RcaEvent(date=e.date, description=e.description, source_refs=list(e.source_refs))
                for e in draft.events],
        identified_gaps=[RcaGap(category=g.category, title=g.title, detail=g.detail,
                                source_refs=list(g.source_refs)) for g in draft.identified_gaps],
        action_items=draft.action_items,
        current_standing=draft.current_standing,
        root_cause=draft.root_cause,
        confidence=draft.confidence,
    )


def _ground(result: RcaResult, valid_refs: set[str], catalog: dict[str, RcaEvidence] | None = None) -> RcaResult:
    """Drop any gap not cited to a fetched source; filter event refs; attach human-readable
    evidence (when a ``catalog`` is supplied); record sources used."""
    def attach(refs: list[str]) -> list[RcaEvidence]:
        if not catalog:
            return []
        return [catalog[r] for r in refs if r in catalog]

    for ev in result.events:
        ev.source_refs = [r for r in ev.source_refs if r in valid_refs]
        ev.evidence = attach(ev.source_refs)
    kept = []
    for g in result.identified_gaps:
        g.source_refs = [r for r in g.source_refs if r in valid_refs]
        if g.source_refs:
            g.evidence = attach(g.source_refs)
            kept.append(g)
    result.identified_gaps = kept
    result.sources_used = sorted(valid_refs)
    result.confidence = max(0.0, min(1.0, result.confidence))
    return result


def run_rca(lead_id, *, query=None, issue_type=None, sub_issue_type=None, insurer=None) -> tuple[RcaResult, str]:
    """Autonomously gather case background and return a grounded, evidence-cited ``(RcaResult, model)``."""
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set; cannot run RCA")

    catalog: dict[str, RcaEvidence] = {}
    valid_refs: set[str] = set()

    # Seed deterministically: read tickets up front; derive issue/sub-issue/insurer.
    try:
        tickets = sources.get_open_tickets(lead_id)
    except Exception:
        tickets = {}
    seed_text, seed_frag = _fmt_tickets(tickets)
    catalog.update(seed_frag)
    valid_refs |= set(seed_frag)
    rows = tickets.get("Data") or []
    if rows:
        issue_type = issue_type or rows[0].get("IssueName")
        sub_issue_type = sub_issue_type or rows[0].get("SubIssueName")
        insurer = insurer or rows[0].get("SupplierName")

    # Deterministically pull each ticket's full event log up front, using the
    # ticket's TicketId (the id the log source actually expects). We do NOT leave
    # this to the tool-calling model: the ticket ref token carries the
    # TicketDetailsID, so the model can fetch the wrong id, get an empty log, and
    # silently drop the internal ticket timeline (status changes, escalations,
    # recorded RCA) from the analysis. Same source call — just the right id.
    log_sections: list[str] = []
    for t in rows:
        tid = t.get("TicketId")
        if not tid:
            continue
        try:
            log_text, log_frag = _fmt_logs(sources.get_ticket_logs(tid), tid)
        except Exception:
            continue  # a failing log fetch must not abort the RCA
        catalog.update(log_frag)
        valid_refs |= set(log_frag)
        log_sections.append(f"Ticket log for Ticket ID {tid}:\n{log_text}")

    parts = [
        f"Lead id: {lead_id}",
        f"Customer message: {query}" if query else "Customer message: (not provided)",
        f"Issue: {issue_type} / {sub_issue_type}; Insurer: {insurer}",
        "",
        "Open tickets:",
        seed_text,
    ]
    if log_sections:
        parts += ["", *log_sections]
    user = "\n".join(parts)
    messages: list = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]

    client = llm.get_client()
    for _ in range(settings.rca_max_iters):
        resp = client.chat.completions.create(
            model=settings.openai_rca_model, messages=messages,
            tools=_TOOLS, tool_choice="auto", temperature=0,
        )
        msg = resp.choices[0].message
        messages.append(msg)
        if not msg.tool_calls:
            break
        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            try:
                text, frag = _dispatch(lead_id, tc.function.name, args)
            except Exception as exc:  # one failing source must not abort the whole RCA
                text, frag = (f"{tc.function.name} unavailable: {exc}", {})
            catalog.update(frag)
            valid_refs |= set(frag)
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": text})

    draft = _synthesize(messages, valid_refs)
    result = _to_result(draft, issue_type, sub_issue_type, insurer)
    return _ground(result, valid_refs, catalog), settings.openai_rca_model
