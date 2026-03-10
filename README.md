# Padel CLI (PlayByPoint-based clubs)

Small command-line app that can:

This was built for clubs that route booking through `book.padelstore.co.il` (PlayByPoint stack), which is what appears behind the `Migrashim+` app.

## 1) Install

```powershell
cd padel-cli
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 2) Login once

```powershell
python padel_cli.py login --email "you@example.com" --password "your_password"
```

This stores session cookies in `.session_cookies.json`.

## 3) Find your club slug (recommended first)

```powershell
python padel_cli.py clubs --query rishon
```

Use the printed `CLUB SLUG` value in `upcoming`, `availability`, and `book` commands.

## 4) Print upcoming reservations

```powershell
python padel_cli.py upcoming --club-slug hamacabiahramatgan
```

If your club slug is different, replace `hamacabiahramatgan`.

## 5) Check availability

```powershell
python padel_cli.py availability --date 2026-03-12 --start 20:00 --end 21:30 --club-slug hamacabiahramatgan
```

## 6) Book a court

Dry-run first (prints payload/endpoints only):

```powershell
python padel_cli.py book --date 2026-03-12 --start 20:00 --end 21:30 --court-id 123 --players 4 --dry-run --club-slug hamacabiahramatgan
```

Real request:

```powershell
python padel_cli.py book --date 2026-03-12 --start 20:00 --end 21:30 --court-id 123 --players 4 --club-slug hamacabiahramatgan
```

## 7) Send upcoming reservations as a WhatsApp poll

This uses [green-api.com](https://green-api.com) (free tier available) to send a poll to your WhatsApp group — just like the screenshot below.

### First-time setup

1. Sign up at [https://green-api.com](https://green-api.com) and create a new instance.
2. Scan the QR code with your WhatsApp to link it.
3. Copy your **Instance ID** and **API Token** from the dashboard.

### Find your group ID

```powershell
python padel_cli.py wa-groups --instance-id "YOUR_INSTANCE_ID" --token "YOUR_TOKEN"
```

Copy the ID (digits only) of the group you want to send the poll to.

### Preview the poll (dry-run)

```powershell
python padel_cli.py --base-url "https://app.playbypoint.com" --club-slug "rishonlezion" wa-poll --instance-id "YOUR_INSTANCE_ID" --token "YOUR_TOKEN" --group-id "YOUR_GROUP_ID" --dry-run
```

### Send the poll

```powershell
python padel_cli.py --base-url "https://app.playbypoint.com" --club-slug "rishonlezion" wa-poll --instance-id "YOUR_INSTANCE_ID" --token "YOUR_TOKEN" --group-id "YOUR_GROUP_ID"
```

You can also use environment variables to avoid typing credentials every time:

```powershell
$env:GREENAPI_INSTANCE_ID="YOUR_INSTANCE_ID"
$env:GREENAPI_TOKEN="YOUR_TOKEN"
$env:GREENAPI_GROUP_ID="YOUR_GROUP_ID"
python padel_cli.py --base-url "https://app.playbypoint.com" --club-slug "rishonlezion" wa-poll
```

## Notes

You can pass padel credentials via env vars:

```powershell
$env:PADEL_EMAIL="you@example.com"
$env:PADEL_PASSWORD="your_password"
python padel_cli.py login
```
