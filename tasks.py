"""Project task runner.  Usage:  uv run python tasks.py <command>

Commands:
  seed    Generate the mock systems-of-record (identity.db — the CRM stand-in)
  eval    Run the golden-set scorecard through the real graph
  smoke   Push a few social posts through the real intake → adjudicate → track pipeline
  mcp     Run the MCP server standalone (stdio)
  api     Run the FastAPI backend (single worker, port 8000)
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path


def seed() -> None:
    from data.gen.gen_identity import generate
    print("seeded identity.db:", generate())


def eval_cmd() -> None:
    from evals.run_eval import run, scorecard
    scorecard(asyncio.run(run()))


def mcp() -> None:
    subprocess.run([sys.executable, "-m", "mcp_server.server"], check=False)


def api() -> None:
    subprocess.run([sys.executable, "-m", "uvicorn", "app.api.main:app",
                    "--port", "8000", "--workers", "1"], check=False)


def _line(title: str) -> None:
    print("\n" + "=" * 74 + f"\n {title}\n" + "=" * 74)


async def _smoke() -> None:
    """Exercise the production ingress end-to-end (offline, deterministic)."""
    os.environ.setdefault("USE_STUB_LLM", "true")
    from app.config import settings
    settings.mcp_mode = "direct"

    from app.schemas import Engagement, Platform, SocialPost
    from app.service import create_complaint, record_engagement
    from app.trace.store import get_store
    from data.gen.gen_identity import generate

    if not Path(settings.identity_db_path).exists():
        generate()
    get_store().reset()

    _line("INTAKE · two reposts of the same health-claim-delay issue + one refund post")
    p1 = SocialPost(
        post_url="https://x.com/angry_user/status/1",
        platform=Platform.TWITTER, author_handle="@angry_user", author_name="Rahul Sharma",
        author_followers=4200, posted_at=None,
        content="@policybazaar my health claim 3021434 pending 10 days, no update! Escalating.",
        engagement=Engagement(likes=120, comments=34, shares=18, views=9000))
    r1 = await create_complaint(p1)
    print(f"  case 1 → {r1['case_id']}  cluster={r1['cluster_id']}  "
          f"status={r1['status']}  priority={r1['priority']}")

    p2 = SocialPost(
        post_url="https://x.com/another/status/2",
        platform=Platform.TWITTER, author_handle="@another_user", author_name="Priya",
        author_followers=89000,
        content="Same here! health claim delayed for days at policybazaar, no response. Awful.",
        engagement=Engagement(likes=540, comments=120, shares=210, views=55000))
    r2 = await create_complaint(p2)
    print(f"  case 2 → {r2['case_id']}  cluster={r2['cluster_id']}  "
          f"status={r2['status']}  priority={r2['priority']}  "
          f"{'(MERGED into trend)' if r2['cluster_id'] == r1['cluster_id'] else '(new cluster)'}")

    p3 = SocialPost(
        post_url="https://play.google.com/review/3",
        platform=Platform.PLAY_STORE, author_name="Meena Iyer",
        content="Refund not received after cancellation, very disappointed.",
        engagement=Engagement(likes=4, comments=2, shares=0, views=0))
    r3 = await create_complaint(p3)
    print(f"  case 3 → {r3['case_id']}  cluster={r3['cluster_id']}  "
          f"status={r3['status']}  priority={r3['priority']}")

    _line("TRACKING · a second engagement snapshot on the viral post (acceleration)")
    upd = record_engagement(r2["case_id"], Engagement(likes=1500, comments=420, shares=900, views=210000))
    print(f"  case 2 now → priority={upd['priority']}  virality={upd['virality']}  "
          f"trending={upd['trending']}  engagement={upd['engagement_total']}")

    _line("TRENDS")
    for c in get_store().list_clusters():
        print(f"  {c['label']:<28} size={c['size']}  virality={c['virality']}  "
              f"priority={c['priority']}  total_engagement={c['total_engagement']}")
    print()


def smoke() -> None:
    asyncio.run(_smoke())


_COMMANDS = {"seed": seed, "eval": eval_cmd, "smoke": smoke, "mcp": mcp, "api": api}

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    fn = _COMMANDS.get(cmd)
    if fn is None:
        print(__doc__)
    else:
        fn()
