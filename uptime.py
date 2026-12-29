"""Opens a website from outside and posts in Slack when it is down.

Run about every 5 minutes by .github/workflows/uptime.yml. It never touches the
website's code or data. Plain Python only, nothing to install.

What was last reported is kept in a small state file between runs, so a problem
is posted once, and once more when it is over. The state is only moved on after
Slack has accepted the message, so a failed post is tried again next time.
"""
import json
import os
import re
import socket
import ssl
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

# --- Settings: change these for your own site -------------------------------
DOMAIN = "zeemedtechnologies.shop"
HOME = f"https://{DOMAIN}/"
SITEMAP = f"https://{DOMAIN}/sitemap.xml"
PAGE_PATH = "/products/"  # the second page checked: the first sitemap address containing this
EXPECTED_TEXT = "zeemed"  # must appear on both pages, in any mix of capitals
RENEW_DOMAIN = "Renew it at Namecheap, or the website and its links stop working."
RENEW_CERTIFICATE = ("Vercel normally renews it by itself in its last month. "
                     "If this message comes again at 14 days, check Domains in Vercel.")
# -----------------------------------------------------------------------------
REGISTRIES = "https://data.iana.org/rdap/dns.json"  # which registry keeps each ending's records
TRIES, PAUSE, TIMEOUT = 3, 10, 20  # a single hiccup is not an outage
WARN_DAYS = (30, 14, 7, 3, 1)  # one message as each of these is reached


def fetch(url, **headers):
    request = urllib.request.Request(url, headers={"User-Agent": "uptime-check", "Cache-Control": "no-cache",
                                                   **headers})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as reply:
        return reply.read().decode("utf-8", "replace")


def problem_with(open_page, tries=TRIES, pause=PAUSE):
    """None when it opens, else why it did not, after several tries."""
    for attempt in range(tries):
        try:
            open_page()
            return None
        except Exception as e:  # any reason at all means a customer can't see it
            reason = f"HTTP {e.code}" if hasattr(e, "code") else str(getattr(e, "reason", None) or e)
            if attempt + 1 < tries:
                time.sleep(pause)
    return " ".join(reason.split())[:150] or "no answer"


def open_home():
    if EXPECTED_TEXT.lower() not in fetch(HOME).lower():
        raise ValueError("the page opened but is not the shop's")


def open_product():
    """The first product in the sitemap, so removing one product is no outage."""
    found = re.search(rf"<loc>\s*([^<]*{re.escape(PAGE_PATH)}[^<\s]+)", fetch(SITEMAP))
    if not found:
        raise ValueError("no product page is listed in the sitemap")
    if EXPECTED_TEXT.lower() not in fetch(found.group(1)).lower():
        raise ValueError("the page opened but is not the shop's")


def certificate_expiry():
    context = ssl.create_default_context()
    with socket.create_connection((DOMAIN, 443), timeout=TIMEOUT) as raw:
        with context.wrap_socket(raw, server_hostname=DOMAIN) as secure:
            return datetime.fromtimestamp(ssl.cert_time_to_seconds(secure.getpeercert()["notAfter"]), timezone.utc)


def domain_expiry():
    """Asks the ending's own registry. Shared lookup sites such as rdap.org turn
    GitHub's servers away for making too many requests."""
    ending = DOMAIN.rsplit(".", 1)[-1].lower()
    registry = next((urls[0] for endings, urls in json.loads(fetch(REGISTRIES))["services"] if ending in endings), None)
    if registry is None:
        raise ValueError(f"no public record is kept for .{ending} domains")
    for event in json.loads(fetch(f"{registry.rstrip('/')}/domain/{DOMAIN}"))["events"]:
        if event["eventAction"] == "expiration":
            return datetime.fromisoformat(event["eventDate"][:19] + "+00:00")
    raise ValueError("the domain record gives no expiry date")


def schedule_expiry():
    """GitHub stops scheduled runs in a public repository after 60 days without
    a change to it, which would end these alerts in silence."""
    token = os.environ.get("GITHUB_TOKEN")
    repo = json.loads(fetch(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}",
                            **({"Authorization": f"Bearer {token}"} if token else {})))
    return datetime.fromisoformat(repo["pushed_at"][:19] + "+00:00") + timedelta(days=60)


def check_pages(state, now, post, pages):
    problems = [f"{name}: {why}" for name, why in ((n, problem_with(p)) for n, p in pages) if why]
    print("Problems:", problems or "none")
    since = state.get("down_since")
    if problems and not since:
        post(f":red_circle: *{DOMAIN} is not opening.*\n" + "\n".join(f"• {p}" for p in problems)
             + "\nI'll post again when it is back.")
        state["down_since"] = now.isoformat()
    elif since and not problems:
        minutes = max(1, round((now - datetime.fromisoformat(since)).total_seconds() / 60))
        length = f"{minutes} minutes" if minutes < 120 else f"{minutes // 60} hours"
        post(f":large_green_circle: *{DOMAIN} is back up*, after about {length}.")
        state["down_since"] = None


def check_expiry(state, now, post, key, find, message, warn_days=WARN_DAYS):
    """Once a day. If the lookup fails, the last date it gave is used."""
    if state.get(f"{key}_checked") != now.date().isoformat():
        try:
            state[key] = find().isoformat()
            state[f"{key}_checked"] = now.date().isoformat()
        except Exception as e:
            print(f"::warning::Could not look up {key}: {e}")
    if not state.get(key):
        return
    expiry = datetime.fromisoformat(state[key])
    days = (expiry - now) // timedelta(days=1)
    print(key, f"{expiry:%Y-%m-%d}", f"({days} days)")
    reached = [d for d in warn_days if days <= d]
    level = f"{expiry.date()}:{min(reached)}" if reached else None  # a renewal starts afresh
    if level and state.get(f"{key}_warned") != level:
        when = f"runs out in {days} day(s)" if days >= 0 else "HAS RUN OUT"
        post(f":warning: *{message[0]} {when}* ({expiry:%d %b %Y}). {message[1]}")
        state[f"{key}_warned"] = level


def slack(text):
    request = urllib.request.Request(os.environ["SLACK_WEBHOOK_URL"], json.dumps({"text": text}).encode(),
                                     {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT):
            pass
    except Exception as e:  # never print the address: it is the secret
        sys.exit(f"::error::Slack did not accept the message ({getattr(e, 'code', type(e).__name__)}). "
                 "Check the SLACK_WEBHOOK_URL secret.")
    print("Posted in Slack:", text.splitlines()[0])


def main(path):
    testing = os.environ.get("TEST_MESSAGE") == "true"
    if not os.environ.get("SLACK_WEBHOOK_URL"):
        text = "The SLACK_WEBHOOK_URL secret is not set, so nobody can be alerted."
        if testing:
            sys.exit("::error::" + text)
        print("::warning::" + text)
        return
    if testing:
        slack(f":wave: Test from the {DOMAIN} uptime check. Alerts will appear here.")
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {}
    now = datetime.now(timezone.utc)
    before = json.dumps(state, sort_keys=True)
    try:
        check_pages(state, now, slack, (("Home page", open_home), ("Product page", open_product)))
        check_expiry(state, now, slack, "domain", domain_expiry, (
            f"The domain {DOMAIN}", RENEW_DOMAIN))
        check_expiry(state, now, slack, "certificate", certificate_expiry, (
            f"The security certificate for {DOMAIN}", RENEW_CERTIFICATE))
        if os.environ.get("GITHUB_REPOSITORY"):
            check_expiry(state, now, slack, "schedule", schedule_expiry, (
                "This website check", "GitHub switches it off after 60 days with no change to its repository. "
                "Edit any line of the README there to keep it running."), warn_days=(10, 3))
    finally:  # keep what was already posted, even if a later post failed
        changed = json.dumps(state, sort_keys=True) != before
        if changed:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(state, f)
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
                f.write(f"changed={'true' if changed else 'false'}\n")


if __name__ == "__main__":
    main(sys.argv[1])
