# Padel CLI (PlayByPoint-based clubs)

Small command-line app that can:

This was built for clubs that route booking through `book.padelstore.co.il` (PlayByPoint stack), which is what appears behind the `Migrashim+` app.

## 1) Install

```powershell
cd C:\Users\eshavit\padel-cli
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

## Notes


```powershell
$env:PADEL_EMAIL="you@example.com"
$env:PADEL_PASSWORD="your_password"
python padel_cli.py login
```
