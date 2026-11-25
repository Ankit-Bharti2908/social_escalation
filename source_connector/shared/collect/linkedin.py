"""Collect LinkedIn posts mentioning PolicyBazaar into a CSV the pipeline reads.

USE A DUMMY ACCOUNT. Automated LinkedIn access violates their User Agreement
and accounts get checkpointed/banned. This is best-effort and may break when
LinkedIn shows a captcha / verification challenge.

Credentials come from a local .env file (see .env.example) or environment
variables — never hardcode them, never paste them into chat.

Setup (one time):
    python3 -m pip install playwright
    python3 -m playwright install chromium
    cp .env.example .env        # then edit .env with the dummy account

Run:
    python3 collect/linkedin.py
    python3 main.py ingest data/linkedin_collected.csv   # structure + store

Output CSV columns match what ingest/extract expect:
    platform, author_name, author_handle, post_url, posted_at, text,
    likes, comments, shares
"""
import json
import os
import re
import sys
import time
from getpass import getpass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = ROOT / "data" / "linkedin_collected.json"
AUTH_STATE = ROOT / ".auth" / "linkedin.json"   # reuse login between runs


_AGE_UNITS = {"m": 1, "h": 60, "d": 1440, "w": 10080, "mo": 43200, "yr": 525600}


def _first_int(match):
    """Pull an int out of a regex match like '1,234 reactions'. None if no match."""
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


def fetch_post_url(page, container):
    """Get a post's permalink via the '...' menu -> Copy link to post -> clipboard.
    Returns '' on any failure. Costs one extra click per post."""
    try:
        menu = container.locator('button[aria-label^="Open control menu"]').first
        if not menu.count():
            return ""
        menu.click()
        page.wait_for_timeout(900)
        copy = page.get_by_text("Copy link to post", exact=False).first
        if not copy.count():
            page.keyboard.press("Escape")
            return ""
        copy.click()
        page.wait_for_timeout(800)
        url = page.evaluate("navigator.clipboard.readText()") or ""
        page.keyboard.press("Escape")          # close any toast/menu
        return url.split("?")[0]               # drop tracking query params
    except Exception:
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass
        return ""


def age_minutes(posted_at):
    """Convert LinkedIn relative time ('15m','1h','3w') to minutes. None if unknown."""
    if not posted_at:
        return None
    m = re.match(r"(\d+)\s*(mo|yr|m|h|d|w)", posted_at.strip())
    if not m:
        return None
    return int(m.group(1)) * _AGE_UNITS[m.group(2)]


def load_dotenv(path=ROOT / ".env"):
    """Tiny .env loader so we don't need an extra dependency."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip())


def get_credentials():
    email = os.environ.get("LINKEDIN_EMAIL")
    password = os.environ.get("LINKEDIN_PASSWORD")
    if not email:
        email = input("Dummy LinkedIn email: ").strip()
    if not password:
        # getpass keeps the password off the screen and out of history
        password = getpass("Dummy LinkedIn password: ")
    return email, password


def write_rows(rows):
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nWrote {len(rows)} posts -> {OUT_JSON}")
    print("Next: python3 main.py ingest data/linkedin_collected.json")


def _harvest_page(page, max_age, fetch_urls, stats=None, scrolls=14):
    """Generator: scroll incrementally and YIELD each new post the moment it's
    parsed (true per-post streaming) rather than returning the whole page at once.

    `stats` (optional dict) accumulates {'skipped': N} for posts dropped by the
    age filter. Page-level dedup (by text) prevents re-yielding the same card
    across scroll rounds.
    """
    seen = set()
    stop = False
    for _ in range(scrolls):
        containers = page.locator('[componentkey$="FeedType_FLAGSHIP_SEARCH"]')
        for i in range(containers.count()):
            c = containers.nth(i)
            # Post commentary lives in <p data-testid="expandable-text-box">.
            # (LinkedIn dropped the old componentkey="feed-commentary" name and
            # now uses random-UUID componentkeys + hashed classes, so this
            # data-testid is the stable hook. Old name kept as a fallback.)
            body = c.locator(
                '[data-testid="expandable-text-box"], [componentkey^="feed-commentary"]'
            ).first
            if not body.count():
                continue
            text = (body.inner_text() or "").strip().replace("\n", " ")
            text = re.sub(r"\s*(?:…|\.\.\.)?\s*(?:see more|more)\s*$", "", text).strip()
            if not text:
                continue
            key = text[:120]
            if key in seen:        # already yielded this card on an earlier scroll
                continue
            seen.add(key)
            full = c.inner_text() or ""
            raw = [l.strip() for l in full.split("\n") if l.strip()]
            author = next((l for l in raw if l != "Feed post"), "")
            posted_at = ""
            for line in raw:
                m = re.match(r"^(\d+)\s*(m|h|d|w|mo|yr)\b", line)
                if m:
                    posted_at = m.group(0).strip()
                    break
            if max_age:
                age = age_minutes(posted_at)
                if age is None:
                    # No readable timestamp — skip it, but don't stop (its
                    # position in the feed is uncertain).
                    if stats is not None:
                        stats["skipped"] = stats.get("skipped", 0) + 1
                    continue
                if age > max_age:
                    # Latest sort => newest first, so everything below is older
                    # too. Stop scrolling entirely.
                    stop = True
                    break
            prof = c.locator('a[href*="/in/"]').first
            author_url = prof.get_attribute("href").split("?")[0] if prof.count() else ""
            hm = re.search(r"/in/([^/?#]+)", author_url)
            handle = hm.group(1) if hm else ""
            likes = _first_int(re.search(r"([\d,]+)\s+reaction", full))
            comments = _first_int(re.search(r"([\d,]+)\s+comment", full))
            shares = _first_int(re.search(r"([\d,]+)\s+repost", full))
            attachments = []
            for img in c.locator('img[src*="feedshare"], img[src*="dms/image"]').all():
                src = img.get_attribute("src") or ""
                if "feedshare" in src and src not in attachments:
                    attachments.append(src)
            link_el = c.locator('a[href*="/feed/update/"], a[href*="/posts/"]').first
            href = link_el.get_attribute("href").split("?")[0] if link_el.count() else ""
            if not href and fetch_urls:
                href = fetch_post_url(page, c)
            yield {
                "platform": "linkedin",
                "author_name": author,
                "author_handle": handle,
                "author_url": author_url,
                "followers": None,
                "post_url": href or "",
                "posted_at": posted_at,
                "text": text,
                "likes": likes,
                "comments": comments,
                "shares": shares,
                "attachments": attachments,
            }
        if stop:        # hit a post older than the window — no point scrolling on
            break
        # load more, then the next round picks up newly-rendered cards
        page.mouse.wheel(0, 4000)
        page.wait_for_timeout(1200)


def stream(terms=None, max_age=None, headless=None, fetch_urls=None):
    """Generator: yield deduped raw post dicts as they're harvested.

    Explicit args win; anything left None falls back to .env. Used both by
    run() (collect into a list) and the API's streaming endpoint.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit(
            "Playwright not installed. Run:\n"
            "  python3 -m pip install playwright\n"
            "  python3 -m playwright install chromium"
        )

    load_dotenv()
    email, password = get_credentials()
    if terms is None:
        terms = [t.strip() for t in os.environ.get("SEARCH_TERMS", "PolicyBazaar").split(",") if t.strip()]
    if headless is None:
        headless = os.environ.get("HEADLESS", "0") == "1"
    if max_age is None:
        try:
            max_age = int(os.environ.get("MAX_AGE_MINUTES", "0"))
        except ValueError:
            max_age = 0
    if fetch_urls is None:
        fetch_urls = os.environ.get("FETCH_POST_URL", "1") == "1"
    if max_age:
        print(f"(only keeping posts from the past {max_age} minutes)")

    seen = set()
    stats = {"skipped": 0}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        # Reuse a saved session if we have one (fewer logins = fewer challenges)
        # clipboard perms let us read the "Copy link to post" permalink
        ctx_args = {"permissions": ["clipboard-read", "clipboard-write"]}
        if AUTH_STATE.exists():
            ctx_args["storage_state"] = str(AUTH_STATE)
        context = browser.new_context(**ctx_args)
        page = context.new_page()

        # --- Log in only if we don't already have a session ---
        if not AUTH_STATE.exists():
            print("Logging in...")
            page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded")
            page.wait_for_timeout(2000)
            # LinkedIn rotates the field IDs (random React ids, no name attr) and
            # renders two forms — one hidden. Target the VISIBLE input by type.
            email_box = page.locator("input[type=email]:visible").first
            pass_box = page.locator("input[type=password]:visible").first
            email_box.wait_for(timeout=20000)
            email_box.fill(email)
            pass_box.fill(password)
            # The submit button is type="button" (not submit), so pressing Enter
            # on the password field is the reliable way to submit. Button = fallback.
            pass_box.press("Enter")
            page.wait_for_timeout(5000)
            if "/login" in page.url:  # Enter didn't submit — click the button instead
                try:
                    page.get_by_role("button", name="Sign in", exact=True).first.click()
                    page.wait_for_timeout(5000)
                except Exception:
                    pass
            page.wait_for_timeout(5000)
            low_url = page.url.lower()
            if "checkpoint" in low_url or "captcha" in low_url or "challenge" in low_url:
                print("\n>>> LinkedIn is asking for verification (captcha / OTP).")
                print(">>> Complete it in the open browser window, then press Enter here.")
                if headless:
                    print(">>> You're in headless mode — set HEADLESS=0 in .env to see the window.")
                input()
            AUTH_STATE.parent.mkdir(parents=True, exist_ok=True)
            context.storage_state(path=str(AUTH_STATE))
            print("Login session saved (will be reused next run).")

        # --- Search each term and scrape the content feed ---
        for term in terms:
            print(f"\nSearching: {term}")
            kw = term.replace(' ', '%20')
            all_url = f"https://www.linkedin.com/search/results/all/?keywords={kw}"
            content_url = f"https://www.linkedin.com/search/results/content/?keywords={kw}"
            # Open the 'All' tab and CLICK the Posts cluster's "Show all" button.
            # Clicking expands to the full result set (~10x more posts); going
            # straight to the content URL only returns a small preview.
            # Latest results only. The "Show all" click first unlocks the full
            # result set (direct nav only returns a tiny preview); then we
            # switch to the Latest sort and harvest just that.
            try:
                page.goto(all_url, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(3500)
                show_all = page.get_by_role("button", name="Show all")
                if not show_all.count():
                    show_all = page.get_by_role("link", name="Show all")
                for i in range(show_all.count()):
                    try:
                        show_all.nth(i).click()
                        page.wait_for_timeout(4000)
                        if "/search/results/content/" in page.url:
                            break
                        page.go_back()
                        page.wait_for_timeout(2500)
                    except Exception:
                        pass
                # Now sort the (unlocked) results by Latest and harvest.
                page.goto(content_url + "&sortBy=%22date_posted%22",
                          wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(3500)
                new = 0
                for r in _harvest_page(page, max_age, fetch_urls, stats):
                    key = r["text"][:120]
                    if key and key not in seen:
                        seen.add(key)
                        new += 1
                        yield r          # stream each new post out immediately
                print(f"  latest: {new} new posts")
            except Exception as e:
                print(f"  skipping '{term}' — navigation failed: {e}")
                continue

        browser.close()

    if max_age:
        print(f"(skipped {stats['skipped']} posts older than {max_age} min)")


def run(terms=None, max_age=None, headless=None, fetch_urls=None):
    """Collect posts into a list and write the JSON file (wraps stream())."""
    deduped = list(stream(terms, max_age, headless, fetch_urls))
    write_rows(deduped)
    return deduped


def metrics(post_url, headless=None):
    """Return {'likes', 'comments'} for a single LinkedIn post.

    Reuses the saved login session in .auth/linkedin.json. Raises RuntimeError
    on failure.
    """
    if not post_url or not post_url.strip():
        raise RuntimeError("post_url is required")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError(
            "Playwright not installed. Run: python3 -m pip install playwright "
            "&& python3 -m playwright install chromium"
        )

    load_dotenv()
    if headless is None:
        headless = os.environ.get("HEADLESS", "0") == "1"
    if not AUTH_STATE.exists():
        raise RuntimeError(
            "No saved LinkedIn session (.auth/linkedin.json). Run a collect "
            "first to log in, then retry."
        )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        context = browser.new_context(storage_state=str(AUTH_STATE))
        page = context.new_page()
        try:
            page.goto(post_url.split("?")[0], wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3500)
            if "login" in page.url.lower() or "authwall" in page.url.lower():
                raise RuntimeError("Session expired — LinkedIn redirected to login.")
            # The standalone post renders its counts in the social-counts bar;
            # fall back to the whole page text if that container isn't found.
            bar = page.locator('[class*="social-details-social-counts"]').first
            text = (bar.inner_text() if bar.count() else page.inner_text("body")) or ""
            likes = _first_int(re.search(r"([\d,]+)\s+reaction", text))
            comments = _first_int(re.search(r"([\d,]+)\s+comment", text))
            return {"platform": "linkedin", "post_url": post_url,
                    "likes": likes or 0, "comments": comments or 0}
        finally:
            browser.close()


def _find_comment_submit(page, editor):
    """Locate the comment box's blue submit button.

    LinkedIn ships hashed, rotating class names, so we can't match on classes.
    The submit button is the one whose accessible name is Post/Comment/Reply,
    has NO icon (the post's action-bar "Comment" button carries an svg), and
    lives inside the editor's own subtree. Returns a locator or None.
    """
    candidates = page.get_by_role("button", name=re.compile(r"^(Post|Comment|Reply)$", re.I))
    ed = editor.element_handle()
    for i in range(candidates.count()):
        b = candidates.nth(i)
        is_submit = b.evaluate(
            """(el, ed) => {
                if (el.querySelector('svg')) return false;   // action-bar buttons have an icon
                let n = ed;                                   // walk up from the editor
                for (let k = 0; k < 8 && n; k++) { if (n.contains(el)) return true; n = n.parentElement; }
                return false;
            }""", ed)
        if is_submit:
            return b
    return None


def _comment_posted(page, message):
    """Re-read the page and confirm `message` now appears as a posted comment.

    Two independent signals must both hold: the editor has been cleared (LinkedIn
    empties it only after a successful submit) and the message text is visible in
    a rendered comment. Used to turn an optimistic "clicked submit" into a
    verified result.

    We match only the FIRST line of the message, whitespace-collapsed and capped
    short: LinkedIn renders blank lines as separate blocks (so the full multi-line
    text is never one contiguous text node) and collapses long comments behind a
    "…more" link (so the tail isn't in the visible DOM). Matching a short first-
    line snippet avoids both pitfalls.
    """
    first_line = next((ln.strip() for ln in message.splitlines() if ln.strip()),
                      message.strip())
    snippet = re.sub(r"\s+", " ", first_line)[:50].strip()
    try:
        editor = page.locator('div.ql-editor[contenteditable="true"]').first
        cleared = (not editor.count()) or not (editor.inner_text() or "").strip()
    except Exception:
        cleared = False
    try:
        shown = page.get_by_text(snippet, exact=False)
        visible = shown.count() > 0 and shown.first.is_visible()
    except Exception:
        visible = False
    return cleared and visible


def comment(post_url, message, headless=None):
    """Post `message` as a comment on the LinkedIn post at `post_url`.

    Reuses the saved login session in .auth/linkedin.json (run a collect first,
    or log in once, so the session exists). Returns a result dict; raises
    RuntimeError with a readable message on failure.
    """
    if not post_url or not post_url.strip():
        raise RuntimeError("post_url is required")
    if not message or not message.strip():
        raise RuntimeError("message is required")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError(
            "Playwright not installed. Run: python3 -m pip install playwright "
            "&& python3 -m playwright install chromium"
        )

    load_dotenv()
    if headless is None:
        headless = os.environ.get("HEADLESS", "0") == "1"
    if not AUTH_STATE.exists():
        raise RuntimeError(
            "No saved LinkedIn session (.auth/linkedin.json). Run a collect "
            "first to log in, then retry."
        )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        context = browser.new_context(storage_state=str(AUTH_STATE))
        page = context.new_page()
        try:
            page.goto(post_url.split("?")[0], wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)
            if "login" in page.url.lower() or "authwall" in page.url.lower():
                raise RuntimeError("Session expired — LinkedIn redirected to login.")

            # Open the comment box: click the post's "Comment" action, then the
            # rich-text editor (a contenteditable Quill field) appears.
            try:
                page.get_by_role("button", name=re.compile("^Comment", re.I)).first.click(timeout=8000)
                page.wait_for_timeout(1500)
            except Exception:
                pass  # editor is sometimes already present without clicking

            editor = page.locator('div.ql-editor[contenteditable="true"]').first
            if not editor.count():
                editor = page.locator('[role="textbox"][contenteditable="true"]').first
            editor.wait_for(timeout=15000)
            editor.click()
            editor.type(message, delay=20)
            page.wait_for_timeout(800)

            # Submit. The blue submit button shares the editor's subtree and has
            # no icon — see _find_comment_submit. (The old class-based selectors
            # silently matched nothing and fell back to the action-bar "Comment"
            # button, which just reopened the box and never posted.)
            submit = _find_comment_submit(page, editor)
            if submit is None:
                raise RuntimeError(
                    "Could not find the comment submit button — LinkedIn's layout "
                    "may have changed.")
            submit.click(timeout=8000)
            page.wait_for_timeout(3500)

            # Re-read step: confirm the comment actually published before we
            # report success. Clicking submit is not proof — a disabled button,
            # a moderation block, or a layout change can swallow the click.
            if not _comment_posted(page, message):
                shot = ROOT / ".debug" / "linkedin_comment_unconfirmed.png"
                try:
                    shot.parent.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(shot))
                except Exception:
                    shot = None
                raise RuntimeError(
                    "Comment submit was clicked but the comment did not appear on "
                    "the post (re-read confirmation failed)."
                    + (f" Saved screenshot: {shot}" if shot else ""))
            return {"platform": "linkedin", "post_url": post_url,
                    "message": message, "status": "posted", "confirmed": True}
        finally:
            browser.close()


if __name__ == "__main__":
    run()
