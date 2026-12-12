# Avengers: Doomsday ticket alerts for Salem

The GitHub Actions job checks 17 December 2026 every five minutes, including midnight to 6 AM IST. It compares all English formats at ROX DNC Theatres and separately tracks the earliest English Infinity Vision show at each Salem cinema, including ROX. A later Infinity Vision show at a different cinema can still trigger an alert.

The first listing and any new earliest time trigger Slack and Resend. If seats are already available, one booking alert replaces the listing alert. Otherwise a second alert follows when BookMyShow reports availability for that time. An identical ROX and Infinity Vision match is combined. The link opens the event for the date. Availability can change before checkout.

## 1. Connect Slack

1. Sign in to a Slack workspace and create a dedicated channel such as #ticket-alerts. Join the channel.
2. Visit [Slack apps](https://api.slack.com/apps), select **Create New App**, choose **Pick features** or **From scratch**, name it BMS Alerts and choose your workspace. If the four-step wizard appears, finish it as follows.
   - **Step 2 of 4** (scopes). Leave both Bot scopes and User scopes at zero and click **Continue**.
   - **Step 3 of 4** (events). Leave both Bot events and Workspace events at zero and click **Continue**. This notifier only sends alerts.
   - **Step 4 of 4**. Review the app and finish creating it.
3. In the app's settings sidebar, open **Incoming Webhooks**, turn on **Activate Incoming Webhooks**, select **Add New Webhook to Workspace**, choose **#ticket-alerts** and click **Allow**. A workspace admin may need to approve it.
4. Copy the full webhook URL to the GitHub secret below. It is a credential. Keep it out of commits, screenshots and chat. No bot token is needed. See [Slack's instructions](https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks/).
5. On your phone, sign into the same workspace. Open the channel, tap its name and set notifications to **All new messages**. In Slack notification preferences, choose immediate mobile delivery even while active on desktop, select an audible sound and check the notification schedule. Allow notifications and sound in phone settings. Check Focus, Do Not Disturb and silent mode. See [Slack notification settings](https://slack.com/help/articles/201355156-Configure-your-Slack-notifications).

## 2. Configure GitHub Actions

Open [repository Actions secrets](https://github.com/AswinSid/bms-ticket-notifier/settings/secrets/actions). Use **New repository secret** for missing entries. Keep existing working Resend credentials.

| Secret | Value |
| --- | --- |
| SLACK_WEBHOOK_URL | Full URL from Slack |
| RESEND_API_KEY | Sending key from [Resend](https://resend.com/api-keys) |
| RESEND_FROM_EMAIL | Sender on a [verified domain](https://resend.com/domains) |
| RESEND_TO_EMAIL | Your recipient address |

When all three Resend secrets are absent, the job warns and sends only Slack alerts. It retains the latest undelivered email per watch for when Resend is configured. Partial configuration fails the run while still attempting Slack.

The scheduled job uses the target in main.py. Old BMS_URL, BMS_DATES, BMS_THEATRE and BMS_TIME repository variables are ignored. The local optional BMS_TIME=morning covers 00:00 through 11:59. Leave it unset for all shows.

## 3. Publish and test

Review the local changes, including existing edits. From the repository root on main, publish when ready.

~~~sh
git add main.py test_main.py README.md .github/workflows/bms-checker.yml
git commit -m "Track Salem English FDFS and Infinity Vision via Slack and Resend"
git push origin main
~~~

1. Enable Actions in the repository. Open [BMS Ticket Checker](https://github.com/AswinSid/bms-ticket-notifier/actions/workflows/bms-checker.yml) on the default branch.
2. Select **Run workflow**, check **Send test alerts without changing show history** and run. Lock your phone and confirm a sound, Slack message and email. Check the run log for each delivery status. A successful webhook only confirms Slack accepted the message.
3. Run again with the box cleared to check real listings. This can send real alerts. Verify the format counts and state commit. Check that scheduled runs follow. GitHub can [delay or skip scheduled runs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).
4. The workflow needs contents write permission and permission to push bms_state.json to main. Check repository rules if the push fails. A failed push can cause repeat alerts. Disable this workflow from its Actions menu after booking or after the event.

## Monitoring and troubleshooting

The checker polls English 2D (ET00439706), 3D (ET00526289), Infinity Vision 2D (ET00526287) and Infinity Vision 3D (ET00526306). It also follows English events advertised in the Salem format selector. It uses BookMyShow labels and event IDs. It cannot verify extra footage, certify a screen, or detect a premium show that BookMyShow leaves unlabelled.

A failed fetch or delivery turns the run red. Successful channels are recorded separately in bms_state.json so the next run retries outstanding alerts. A newer time or booking alert supersedes an older pending alert. The first real run replaces the old movie state. Never put credentials in this file. BookMyShow may block hosted runners or change its response. Check the Actions log if counts stop appearing.

With [uv](https://docs.astral.sh/uv/) installed, run these locally. The first two commands need no credentials.

~~~sh
uv run --frozen python -m unittest -v
uv run --frozen python main.py --dry-run
# Sends real test messages using the four environment variables above
uv run --frozen python main.py --test
~~~
