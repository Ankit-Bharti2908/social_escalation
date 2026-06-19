"""Outbound channel seam.

`post_to_channel` is the single place a real social/email sender plugs in (Twitter DM,
app push, email gateway, …). The default is a no-op that *simulates* the send and records
the intent — the system has no live channel integration, so nothing actually leaves the
building. Swap the body (or dispatch on `channel`) to wire a real provider later; the
caller contract (returns a dict, never raises) must hold so the reviewer flow stays robust.
"""
from __future__ import annotations


async def post_to_channel(channel: str, message: str, *, case_id: str) -> dict:
    """Simulate posting `message` on `channel` for `case_id`. No-op by default.

    Returns a result envelope describing what would have been sent. Never raises.
    """
    return {
        "posted": False,       # True once a real provider actually delivers
        "simulated": True,
        "channel": channel,
        "case_id": case_id,
        "chars": len(message or ""),
    }
