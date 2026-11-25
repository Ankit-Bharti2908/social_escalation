"""One-time MANUAL X/Twitter login — saves the session for the scraper.

X blocks automated logins, so we don't script it. This opens a real browser;
you log in by hand (handle any captcha / OTP / phone check), then press Enter
and the session is saved to .auth/twitter.json. The scraper reuses it after.

Run on a machine with a screen:
    python collect/auth_twitter.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUTH_STATE = ROOT / ".auth" / "twitter.json"


def main():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("Playwright not installed.")

    AUTH_STATE.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)   # must be visible
        context = browser.new_context(locale="en-US")
        page = context.new_page()
        page.goto("https://x.com/login")
        print("\n" + "=" * 60)
        print(">>> Log in to X in the browser window that just opened.")
        print(">>> Type your username + password yourself, solve any")
        print(">>> captcha / OTP / phone verification.")
        print(">>> When your X HOME FEED is fully loaded, come back here")
        print(">>> and press Enter to save the session.")
        print("=" * 60)
        input()
        context.storage_state(path=str(AUTH_STATE))
        print(f"\n✅ Session saved -> {AUTH_STATE}")
        print("Now run:  python collect/twitter.py")
        browser.close()


if __name__ == "__main__":
    main()
