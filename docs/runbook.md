# Runbook

## Settings

| Name | Meaning |
| --- | --- |
| `DATA_DIR` | Folder for the database. Default: `data` |
| `APP_SECRET` | Key for login tokens. Without it, people sign in again after a restart |
| `DEMO_PASSWORD` | Password of the demo users. The page signs in with `demo`, so use the API or single sign-on after a change |
| `LOG_LEVEL` | `INFO` or `ERROR` |

## Health

- `/healthz` answers when the program runs.
- `/metrics.json` shows the number of requests and p50 and p95 times.
- Logs are JSON lines. Every answer has an `X-Request-ID`; search the log for it.

## Problems

| What you see | What to do |
| --- | --- |
| A ticket waits with "systems is not answering" | Fix the system, then answer from the queue or send the message again. |
| An approval failed | Press Approve again. The key makes it safe. |
| The port is already used | Close the other program, or change 8101 in run.bat |

## Backup

Close the program and copy the `data` folder. To restore, put the copy back.

## Security

- Only a lead can approve. The server checks the role, not the screen.
- Two leads who click together create one refund.
- Text from customers is escaped in the page.
- The program listens only on this computer. Before you open it to others: set APP_SECRET, replace the demo login, and use HTTPS.
