# Padel Automation CLI

Automations for PlayByPoint-based padel clubs:
- Login and session handling
- Upcoming reservations and availability checks
- Booking attempts
- WhatsApp poll publishing
- Scheduled jobs for weekly poll + auto-book
- Email invite for new bookings

## Project structure

- `padel/clients.py`: PlayByPoint + WhatsApp API clients
- `padel/parsing.py`: reservation extraction/normalization logic
- `padel/jobs.py`: weekly poll and auto-book job logic
- `padel/mailer.py`: SMTP mail sender
- `padel/cli.py`: CLI command routing
- `tests/`: unit tests

## Install

```powershell
cd padel-cli
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Login

```powershell
python padel_cli.py --base-url "https://app.playbypoint.com" login --email "you@example.com" --password "your_password"
```

You can also use:

```powershell
$env:PADEL_EMAIL="you@example.com"
$env:PADEL_PASSWORD="your_password"
python padel_cli.py --base-url "https://app.playbypoint.com" login
```

## Core commands

Upcoming reservations:

```powershell
python padel_cli.py --base-url "https://app.playbypoint.com" --club-slug "rishonlezion" upcoming
```

Availability:

```powershell
python padel_cli.py --base-url "https://app.playbypoint.com" --club-slug "rishonlezion" availability --date 2026-03-15 --start 21:30 --end 22:30
```

Book court manually:

```powershell
python padel_cli.py --base-url "https://app.playbypoint.com" --club-slug "rishonlezion" book --date 2026-03-15 --start 21:30 --end 22:30 --court-id 2 --players 4
```

## WhatsApp poll

This uses [green-api.com](https://green-api.com).

Find group ID:

```powershell
python padel_cli.py wa-groups --instance-id "YOUR_INSTANCE_ID" --token "YOUR_TOKEN"
```

Send poll from current upcoming reservations:

```powershell
python padel_cli.py --base-url "https://app.playbypoint.com" --club-slug "rishonlezion" wa-poll --instance-id "YOUR_INSTANCE_ID" --token "YOUR_TOKEN" --group-id "YOUR_GROUP_ID"
```

Dry run:

```powershell
python padel_cli.py --base-url "https://app.playbypoint.com" --club-slug "rishonlezion" wa-poll --instance-id "YOUR_INSTANCE_ID" --token "YOUR_TOKEN" --group-id "YOUR_GROUP_ID" --dry-run
```

## Scheduled job 1: Weekly poll (Saturday 20:00)

Command:

```powershell
python padel_cli.py --base-url "https://app.playbypoint.com" --club-slug "rishonlezion" job-weekly-poll --group-id "YOUR_GROUP_ID" --instance-id "YOUR_INSTANCE_ID" --token "YOUR_TOKEN" --title "Padel next week"
```

Behavior:
- Reads your reservations
- Filters next week window: Sunday to Saturday
- Sends poll to WhatsApp group

## Scheduled job 2: Auto-book target slots (daily)

Command:

```powershell
python padel_cli.py --base-url "https://app.playbypoint.com" --club-slug "rishonlezion" job-auto-book --start "21:30" --end "22:30" --days-ahead 14 --players "Sivan Shavit,Sonia Buchshtab,Dany Buchshtab" --invite-email "elik@mrpinv.com"
```

Behavior:
- Runs daily
- Checks next 14 days
- Targets Sun/Tue/Sat at 21:30-22:30
- Skips dates that already have booking
- Tries to book first available court for missing slots
- Sends email invite for each new booking to Elik

## Email setup (required for invite emails)

Set SMTP env vars in hosting/runtime:

```powershell
$env:SMTP_HOST="smtp.gmail.com"
$env:SMTP_PORT="587"
$env:SMTP_USERNAME="your_smtp_user"
$env:SMTP_PASSWORD="your_smtp_password"
$env:SMTP_SENDER="your_sender@email.com"
```

## Recommended free hosting for scheduled jobs

Best freemium option: **GitHub Actions** (especially for public repos).

Why:
- Built-in cron scheduling
- Free minutes for public repositories
- Secure secrets storage
- No always-on laptop required

### Suggested cron schedules

- Weekly poll: `0 20 * * 6` (Saturday 20:00)
- Daily auto-book: `0 6 * * *` (every day, pick your timezone handling)

## Tests

Run unit tests:

```powershell
pytest -q
```
