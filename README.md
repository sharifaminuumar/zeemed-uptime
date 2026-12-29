# Website uptime check

Opens [zeemedtechnologies.shop](https://zeemedtechnologies.shop) and one product
page about every 5 minutes, and posts in Slack once when either fails and once
when both are back.

It also warns before the domain, its security certificate, or this schedule runs
out. GitHub may start a scheduled run several minutes late.

## Setup

Add a Slack incoming webhook as the repository secret `SLACK_WEBHOOK_URL`, then
run **Actions > Website uptime > Run workflow** to get a test message.

This repository is public. Never put a key, password or webhook address in it.
