from __future__ import annotations

import asyncio

from app.schemas import Engagement, Platform, SocialComment, SocialPost
from app.spine.ingest.social_intake import analyze_post, from_social_post, mention_id_for


def _post(**kw) -> SocialPost:
    base = dict(
        post_url="https://x.com/u/1", platform=Platform.TWITTER,
        author_handle="@angry_user", author_name="Rahul Sharma",
        content="@policybazaar my health claim 3021434 pending 10 days, no update!",
        engagement=Engagement(likes=10, comments=2, shares=1, views=500),
    )
    base.update(kw)
    return SocialPost(**base)


def test_stub_analysis_structures_complaint():
    post = _post()
    analysis = asyncio.run(analyze_post(post))
    assert analysis.is_complaint is True
    assert analysis.sentiment.value == "negative"
    assert analysis.topic_label  # a canonical label was produced
    assert "claim" in analysis.topic_label or analysis.topic_keywords


def test_from_social_post_extracts_hard_identifier():
    post = _post()
    analysis = asyncio.run(analyze_post(post))
    m = from_social_post(post, analysis)
    assert m.source == "twitter"
    assert m.sentiment == "negative"
    assert m.author_handle == "@angry_user"
    assert any(i.kind == "claim" and i.value == "3021434" for i in m.extracted_identifiers)
    # social metadata is preserved for tracking
    assert m.raw["post_url"] == "https://x.com/u/1"
    assert m.raw["topic_label"]


def test_mention_id_is_deterministic_per_url():
    a = mention_id_for(_post())
    b = mention_id_for(_post(content="totally different text"))
    assert a == b  # same URL -> same id (dedupe)
    c = mention_id_for(_post(post_url="https://x.com/u/2"))
    assert a != c


def test_appreciation_is_not_a_complaint():
    post = _post(content="Thank you team, my claim was settled in 4 days. Great service!")
    analysis = asyncio.run(analyze_post(post))
    assert analysis.is_complaint is False
    assert analysis.sentiment.value == "positive"


def test_top_comments_survive_into_post():
    post = _post(top_comments=[SocialComment(author="@x", text="same here", likes=3)])
    analysis = asyncio.run(analyze_post(post))
    m = from_social_post(post, analysis)
    assert m.raw["top_comments"][0]["text"] == "same here"
