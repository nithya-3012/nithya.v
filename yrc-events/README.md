# YRC Events

A mobile-first Youth Red Cross event management system built with Flask and SQLite.

## Run locally

```powershell
cd yrc-events
py -3.12 -m pip install -r requirements.txt
py -3.12 app.py
```

Open `http://127.0.0.1:5000`.

## Demo accounts

- Administrator: `admin@yrc.com` / `admin123`
- Student: `student@yrc.edu` / `student123`

## Features

- Student registration and login
- Role-based student and administrator navigation
- Event registration and cancellation rules
- Participation and attendance tracking
- Admin event, student, notification, and CSV management
- CSRF protection, password hashing, two-hour sessions, and blocked accounts
- Light and dark themes

SQLite creates `yrc_events.db` automatically on first launch.
