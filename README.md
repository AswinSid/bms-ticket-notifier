# Avengers: Doomsday ticket alerts for Salem

The Windows scheduled task checks 17 December 2026 once a minute, rotating through one English format per run (about four minutes per format), including midnight to 6 AM IST. It compares all English formats at ROX DNC Theatres and separately tracks the earliest English Infinity Vision show at each Salem cinema, including ROX. A later Infinity Vision show at a different cinema can still trigger an alert.

The first listing and any new earliest time trigger Slack. If seats are already available, one booking alert replaces the listing alert. Otherwise a second alert follows when BookMyShow reports availability for that time. An identical ROX and Infinity Vision match is combined. The link opens the event for the date. Availability can change before checkout.

Each alert and test sends three numbered messages five seconds apart. Failed deliveries resume at the first unsent message. HTTP 403 or 429 pauses scheduled requests for at least 30 minutes.

## 1. Connect Slack

1. Sign in to a Slack workspace and create a dedicated channel such as #ticket-alerts. Join the channel.
2. Visit [Slack apps](https://api.slack.com/apps), select **Create New App**, choose **Pick features** or **From scratch**, name it BMS Alerts and choose your workspace. If the four-step wizard appears, finish it as follows.
   - **Step 2 of 4** (scopes). Leave both Bot scopes and User scopes at zero and click **Continue**.
   - **Step 3 of 4** (events). Leave both Bot events and Workspace events at zero and click **Continue**. This notifier only sends alerts.
   - **Step 4 of 4**. Review the app and finish creating it.
3. In the app's settings sidebar, open **Incoming Webhooks**, turn on **Activate Incoming Webhooks**, select **Add New Webhook to Workspace**, choose **#ticket-alerts** and click **Allow**. A workspace admin may need to approve it.
4. Use the full webhook URL for the encrypted local setup below. It is a credential. Keep it out of commits, screenshots and chat. No bot token is needed. See [Slack's instructions](https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks/).
5. On your phone, sign into the same workspace. Open the channel, tap its name and set notifications to **All new messages**. In Slack notification preferences, choose immediate mobile delivery even while active on desktop, select an audible sound and check the notification schedule. Allow notifications and sound in phone settings. Check Focus, Do Not Disturb and silent mode. See [Slack notification settings](https://slack.com/help/articles/201355156-Configure-your-Slack-notifications).

## 2. Run on Windows

BookMyShow rejected requests from GitHub-hosted runners with HTTP 403. GitHub Actions is now manual only and sends a Slack test using the SLACK_WEBHOOK_URL repository secret. The local checker runs independently.

Keep the laptop awake, online and signed in. Locking Windows is fine. After a restart, sign in again. Keep the project and its virtual environment in place. The task runs once a minute, rotating through one English format per run (about four minutes per format) through 17 December 2026, using the laptop's India time zone. Missed checks resume when Windows is available. The task cannot detect shows during sleep or network outages.

For a fresh installation, run these commands in Windows PowerShell from the project folder with uv installed. The webhook prompt hides input. Windows encrypts it for the signed-in user.

~~~powershell
uv sync --frozen
$dir = Join-Path $env:LOCALAPPDATA 'BMS-Salem-20261217'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
Read-Host 'Slack webhook' -AsSecureString | ConvertFrom-SecureString | Set-Content "$dir\slack.dpapi" -Encoding ascii
powershell.exe -NoProfile -File .\run-local.ps1 -TestAlert
powershell.exe -NoProfile -File .\install-task.ps1
~~~

## 3. Verify or stop

Double-click **Live Status.cmd** to follow the timestamped local log. The panel shows Salem totals and whether the current format matched a watch. Closing it leaves the scheduled checker running. Reopen it after signing in again. The window warns after 150 seconds without new log entries.

The task uses pythonw.exe and background.pyw so individual checks do not open a console. After updating an older installation, run install-task.ps1 once to register the new launcher.

~~~powershell
Get-ScheduledTaskInfo -TaskName BMS-Salem-20261217
Get-Content "$env:LOCALAPPDATA\BMS-Salem-20261217\checks.log" -Tail 12
uv run --frozen python -m unittest -q
uv run --frozen python main.py --dry-run
~~~

Exit 0 means the check succeeded. Inspect the log for failures. The state.json file beside the log tracks earliest times and pending alerts. Failed Slack deliveries retry on subsequent runs. To stop early, run Disable-ScheduledTask -TaskName BMS-Salem-20261217.

The checker polls English 2D (ET00439706), 3D (ET00526289), Infinity Vision 2D (ET00526287) and Infinity Vision 3D (ET00526306). It also follows English events advertised in the Salem format selector. It uses BookMyShow labels and event IDs. It cannot verify extra footage, certify a screen, or detect a premium show that BookMyShow leaves unlabelled.

## ROX auditorium tracking

[BookMyShow lists ROX Salem as RDTS](https://in.bookmyshow.com/cinemas/salem/rox-dnc-theatres-salem/buytickets/RDTS/20261213). The four movie formats are search inputs. The dashboard combines the latest results by explicit auditorium label. [AV Today](https://avtodaymag.com/rox-dnc-in-salem-a-state-of-the-art-cinematic-experience/) reports four auditoriums with two sharing each sound system. Audio alone cannot identify a room.

Local accounts mention [Space and Ripple](https://www.reddit.com/r/SalemTN/comments/1we1aar/salem_best_theatre/) and [Skyline](https://www.reddit.com/r/SalemTN/comments/1xkw22u/best_theatre_in_salem/). These are unverified names, not a numbered seating plan. Named listings appear separately when their numbers are unknown. When no auditorium is given, the earliest unnamed ROX show is tracked separately, with the original audio label in Slack when available. Infinity Vision remains independently monitored across Salem.
