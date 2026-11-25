"""Collect X/Twitter posts mentioning PolicyBazaar into the pipeline's format.

USE A DUMMY ACCOUNT. Automated X access violates their ToS and accounts get
locked. Best-effort; may break on captcha / verification challenges.

Credentials come from .env (see .env.example):
    TWITTER_USERNAME, TWITTER_PASSWORD, TWITTER_EMAIL (email used if X asks)

X is friendlier to scrape than LinkedIn:
  - tweets use stable data-testid attributes
  - each tweet exposes an exact <time datetime=...> and a direct status URL

Run:
    python3 collect/twitter.py
    python3 main.py ingest data/twitter_collected.json
"""
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = ROOT / "data" / "twitter_collected.json"
AUTH_STATE = ROOT / ".auth" / "twitter.json"


def load_dotenv(path=ROOT / ".env"):
    """Load .env into the environment (same loader the other modules use)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip())


def _age_minutes_from_iso(iso):
    """Minutes between an ISO timestamp and now (UTC). None if unparseable."""
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - dt).total_seconds() / 60.0
    except ValueError:
        return None


def write_rows(rows):
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nWrote {len(rows)} tweets -> {OUT_JSON}")
    print("Next: python3 main.py ingest data/twitter_collected.json")


def _login(page, context):
    username = os.environ.get("TWITTER_USERNAME")
    password = os.environ.get("TWITTER_PASSWORD")
    email = os.environ.get("TWITTER_EMAIL")
    if not username or not password:
        sys.exit("Set TWITTER_USERNAME and TWITTER_PASSWORD in .env (dummy account).")

    print("Logging in to X...")
    page.goto("https://x.com/i/flow/login", wait_until="domcontentloaded")
    page.wait_for_timeout(5000)

    next_btn = re.compile("continue|next|log in", re.I)

    # Step 1: username/email (new onboarding flow uses name="username_or_email")
    user_box = page.locator('input[name="username_or_email"]:visible, '
                            'input[autocomplete="username"]:visible').first
    user_box.wait_for(timeout=25000)
    user_box.fill(username)
    page.get_by_role("button", name=next_btn).first.click()
    page.wait_for_timeout(3000)

    # Step 2: X sometimes asks for username/email/phone to verify ("unusual login")
    verify = page.locator('input[data-testid="ocfEnterTextTextInput"]')
    if verify.count():
        verify.first.fill(email or username)
        page.get_by_role("button", name=next_btn).first.click()
        page.wait_for_timeout(3000)

    # Step 3: password
    pass_box = page.locator('input[name="password"]:visible').first
    pass_box.wait_for(timeout=25000)
    pass_box.fill(password)
    page.get_by_role("button", name=next_btn).first.click()
    page.wait_for_timeout(5000)

    if "login" in page.url or "/flow/" in page.url:
        print(">>> X may be asking for a captcha / OTP. Solve it in the window,")
        print(">>> then press Enter here (run with HEADLESS=0 to see it).")
        input()
    AUTH_STATE.parent.mkdir(parents=True, exist_ok=True)
    context.storage_state(path=str(AUTH_STATE))
    print("Login session saved.")


def _metric(card, testid):
    """Pull a count off a tweet action button via its aria-label."""
    el = card.locator(f'[data-testid="{testid}"]').first
    if not el.count():
        return 0
    label = (el.get_attribute("aria-label") or "")
    m = re.search(r"([\d,]+)", label)
    return int(m.group(1).replace(",", "")) if m else 0


def run(terms=None, max_age=None, headless=None, fetch_urls=None):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("Playwright not installed. Run: python3 -m pip install playwright "
                 "&& python3 -m playwright install chromium")

    load_dotenv()
    if terms is None:
        terms = [t.strip() for t in os.environ.get("SEARCH_TERMS", "policybazaar").split(",") if t.strip()]
    if headless is None:
        headless = os.environ.get("HEADLESS", "0") == "1"
    if max_age is None:
        try:
            max_age = int(os.environ.get("MAX_AGE_MINUTES", "0"))
        except ValueError:
            max_age = 0
    if max_age:
        print(f"(only keeping tweets from the past {max_age} minutes)")

    rows, skipped_old = [], 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        ctx_args = {}
        if AUTH_STATE.exists():
            ctx_args["storage_state"] = str(AUTH_STATE)
        context = browser.new_context(**ctx_args)
        page = context.new_page()
        if not AUTH_STATE.exists():
            _login(page, context)

        for term in terms:
            print(f"\nSearching X: {term}")
            q = term.replace(" ", "%20")
            # f=live -> Latest tab (chronological, best for recency)
            url = f"https://x.com/search?q={q}&src=typed_query&f=live"
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60000)
            except Exception as e:
                print(f"  skipping '{term}' — navigation failed: {e}")
                continue
            page.wait_for_timeout(4000)

            seen_ids = set()
            stale_scrolls = 0
            for _ in range(25):
                cards = page.locator('article[data-testid="tweet"]')
                for i in range(cards.count()):
                    c = cards.nth(i)
                    txt_el = c.locator('[data-testid="tweetText"]').first
                    if not txt_el.count():
                        continue
                    text = (txt_el.inner_text() or "").strip().replace("\n", " ")
                    if not text:
                        continue
                    # timestamp + permalink (the <time> sits inside the status link)
                    time_el = c.locator("time").first
                    iso = time_el.get_attribute("datetime") if time_el.count() else ""
                    link = c.locator('a:has(time)').first
                    href = link.get_attribute("href") if link.count() else ""
                    post_url = f"https://x.com{href}" if href.startswith("/") else href
                    tweet_id = post_url or text[:60]
                    if tweet_id in seen_ids:
                        continue
                    seen_ids.add(tweet_id)
                    # author handle from the status URL: /<handle>/status/<id>
                    hm = re.match(r"https://x\.com/([^/]+)/status/", post_url)
                    handle = hm.group(1) if hm else ""
                    name_el = c.locator('[data-testid="User-Name"]').first
                    author = ((name_el.inner_text() or "").split("\n")[0].strip()
                              if name_el.count() else "")
                    if max_age:
                        age = _age_minutes_from_iso(iso)
                        if age is None or age > max_age:
                            skipped_old += 1
                            continue
                    media = []
                    for img in c.locator('[data-testid="tweetPhoto"] img').all():
                        src = img.get_attribute("src") or ""
                        if src:
                            media.append(src)
                    rows.append({
                        "platform": "twitter",
                        "author_name": author,
                        "author_handle": handle,
                        "author_url": f"https://x.com/{handle}" if handle else "",
                        "followers": None,
                        "post_url": post_url,
                        "posted_at": iso,
                        "text": text,
                        "likes": _metric(c, "like"),
                        "comments": _metric(c, "reply"),
                        "shares": _metric(c, "retweet"),
                        "attachments": media,
                    })
                before = len(seen_ids)
                page.mouse.wheel(0, 4000)
                page.wait_for_timeout(1500)
                stale_scrolls = stale_scrolls + 1 if len(seen_ids) == before else 0
                if stale_scrolls >= 3:   # no new tweets after 3 scrolls -> stop
                    break
            print(f"  collected {len(seen_ids)} tweets for this term")

        browser.close()

    if max_age:
        print(f"(skipped {skipped_old} tweets older than {max_age} min)")
    write_rows(rows)
    return rows


def metrics(post_url, headless=None):
    """Return {'likes', 'comments'} for a single X/Twitter post.

    Reuses the saved session in .auth/twitter.json. Raises RuntimeError on
    failure.
    """
    if not post_url or not post_url.strip():
        raise RuntimeError("post_url is required")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("Playwright not installed. Run: python3 -m pip install "
                           "playwright && python3 -m playwright install chromium")

    load_dotenv()
    if headless is None:
        headless = os.environ.get("HEADLESS", "0") == "1"
    if not AUTH_STATE.exists():
        raise RuntimeError(
            "No saved X session (.auth/twitter.json). Run a collect first to "
            "log in, then retry."
        )

    url = post_url.split("?")[0].replace("twitter.com", "x.com")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        context = browser.new_context(storage_state=str(AUTH_STATE))
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3500)
            if "/login" in page.url or "/flow/" in page.url:
                raise RuntimeError("Session expired — X redirected to login.")
            card = page.locator('article[data-testid="tweet"]').first
            card.wait_for(timeout=15000)
            return {"platform": "twitter", "post_url": post_url,
                    "likes": _metric(card, "like"),
                    "comments": _metric(card, "reply")}
        finally:
            browser.close()


def comment(post_url, message, headless=None):
    """Reply to the X/Twitter post at `post_url` with `message`.

    Reuses the saved session in .auth/twitter.json (run a collect first so the
    session exists). Returns a result dict; raises RuntimeError on failure.
    """
    if not post_url or not post_url.strip():
        raise RuntimeError("post_url is required")
    if not message or not message.strip():
        raise RuntimeError("message is required")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("Playwright not installed. Run: python3 -m pip install "
                           "playwright && python3 -m playwright install chromium")

    load_dotenv()
    if headless is None:
        headless = os.environ.get("HEADLESS", "0") == "1"
    if not AUTH_STATE.exists():
        raise RuntimeError(
            "No saved X session (.auth/twitter.json). Run a collect first to "
            "log in, then retry."
        )

    # x.com and twitter.com are interchangeable; normalize to x.com.
    url = post_url.split("?")[0].replace("twitter.com", "x.com")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        context = browser.new_context(storage_state=str(AUTH_STATE))
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3500)
            if "/login" in page.url or "/flow/" in page.url:
                raise RuntimeError("Session expired — X redirected to login.")

            # The reply editor is data-testid="tweetTextarea_0"; clicking the
            # inline reply prompt surfaces it if it isn't already visible.
            box = page.locator('[data-testid="tweetTextarea_0"]').first
            if not box.count():
                try:
                    page.locator('[data-testid="reply"]').first.click(timeout=8000)
                    page.wait_for_timeout(1500)
                    box = page.locator('[data-testid="tweetTextarea_0"]').first
                except Exception:
                    pass
            box.wait_for(timeout=15000)
            box.click()
            box.type(message, delay=20)
            page.wait_for_timeout(800)

            # The reply submit button: inline first, then the modal variant.
            for sel in ('[data-testid="tweetButtonInline"]', '[data-testid="tweetButton"]'):
                btn = page.locator(sel).first
                if btn.count():
                    btn.click(timeout=8000)
                    break
            page.wait_for_timeout(3000)
            return {"platform": "twitter", "post_url": post_url,
                    "message": message, "status": "posted"}
        finally:
            browser.close()


if __name__ == "__main__":
    run()
