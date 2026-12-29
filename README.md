# Website uptime check

[![Website uptime](https://github.com/sharifaminuumar/zeemed-uptime/actions/workflows/uptime.yml/badge.svg?branch=main)](https://github.com/sharifaminuumar/zeemed-uptime/actions/workflows/uptime.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-green.svg)](LICENSE)

Watches [zeemedtechnologies.shop](https://zeemedtechnologies.shop) from outside
and posts in Slack when it stops opening. It runs free on GitHub Actions, in
plain Python, with no server and nothing to install.

## What it does

- Opens the home page and one product page about every 5 minutes.
- Posts **once** when either page fails, and **once** when both are back. It
  does not repeat itself while the site is down.
- Warns 30 days before the domain or its security certificate runs out, then
  again at 14, 7, 3 and 1 day.

The badge shows whether the check itself is running. It does not turn red when
the website is down; that news goes to Slack.

## What the alerts look like

> 🔴 **zeemedtechnologies.shop is not opening.**\
> • Product page: HTTP 500\
> I'll post again when it is back.

> 🟢 **zeemedtechnologies.shop is back up**, after about 15 minutes.

> ⚠️ **The domain zeemedtechnologies.shop runs out in 30 day(s)** (03 Jul 2027).\
> Renew it at Namecheap, or the website and its links stop working.

## How it works

1. GitHub Actions starts [`uptime.py`](uptime.py) on a schedule, set in
   [`uptime.yml`](.github/workflows/uptime.yml).
2. Each page gets three tries, 10 seconds apart, so a brief hiccup is not
   reported. A page must open **and** contain the expected text, so a parked or
   wrong page counts as down.
3. The product page is the first one listed in the sitemap, so removing a
   product does not cause a false alarm.
4. What was last reported is kept between runs in the GitHub Actions cache. It
   moves on only once Slack has accepted the message, so a failed post is tried
   again on the next run.
5. Once a day it looks up when the domain and the certificate run out.

## Use it for your own site

1. **Fork** this repository and keep the fork public. In a private one, each run
   uses at least one of your monthly GitHub Actions minutes.
2. **Set your site** at the top of [`uptime.py`](uptime.py):

   | Setting | What to put |
   | --- | --- |
   | `DOMAIN` | Your domain, such as `example.com` |
   | `HOME`, `SITEMAP` | Your home page and sitemap, if they are not at the usual addresses |
   | `PAGE_PATH` | Part of the address of the second page to check, such as `/blog/` |
   | `EXPECTED_TEXT` | A word that is always on both pages |
   | `RENEW_DOMAIN`, `RENEW_CERTIFICATE` | What the expiry warnings tell you to do |

3. **Create a Slack webhook:** at [api.slack.com/apps](https://api.slack.com/apps),
   create an app, switch on **Incoming Webhooks** and add one for your channel.
4. **Add the secret:** in your fork, open **Settings > Secrets and variables >
   Actions** and add the webhook address as `SLACK_WEBHOOK_URL`.
5. **Switch it on:** open the **Actions** tab and enable workflows, which GitHub
   turns off in new forks. Then choose **Website uptime > Run workflow**. A test
   message should appear in Slack.

Until the secret is added, the check does nothing and says so in its log.

> [!IMPORTANT]
> Keep the webhook address in the secret only. Anyone who has it can post in
> your channel.

## Good to know

- **60-day limit.** GitHub switches off schedules in a public repository after
  60 days with no activity. The check warns in Slack 10 and 3 days before; editing
  any line of this README keeps it running. If it does stop, re-enable it from
  the Actions tab.
- **Runs can be late.** GitHub may start a scheduled run several minutes late, so
  treat "every 5 minutes" as a guide.

## Run the tests

```sh
python3 -m unittest
```

They use no network and post nothing.

## Licence

[MIT](LICENSE)
