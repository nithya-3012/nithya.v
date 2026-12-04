# YRC Events

A Youth Red Cross (YRC) event management website for colleges, built with Python, Django and SQLite. Students can browse and register for events, check attendance, manage their profile and receive notifications. Coordinators can manage events, attendance, students and notifications.

## Run locally

```powershell
cd yrc-events
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed
python manage.py runserver
```

Open <http://127.0.0.1:8000>.

The seed command creates the coordinator account `admin@yrc.com` with password `Admin@123`, plus sample events. Change the coordinator password after the first login.

## Features

- Student registration and profile management
- Browse upcoming and past events; register or cancel
- Present, absent and pending attendance status
- Student notifications and event feedback
- Coordinator dashboard with registrations and attendance rate
- Event creation, editing and deletion
- Attendance management and CSV export
- Notifications and student account blocking
- CSRF protection, hashed passwords and two-hour sessions

## Tests

```powershell
python manage.py test
```
