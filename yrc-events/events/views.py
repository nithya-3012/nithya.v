import csv
from datetime import datetime

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum, Case, When, IntegerField
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import EventForm, FeedbackForm, ProfileForm
from .models import Event, Feedback, Notification, NotificationRead, Participation, User


def coordinator_required(view):
    @login_required
    def wrapped(request, *args, **kwargs):
        if request.user.role != User.Role.ADMIN:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    wrapped.__name__ = view.__name__
    return wrapped


def create_notification(title, message, audience=Notification.Audience.ALL, event=None):
    return Notification.objects.create(
        title=title, message=message, audience=audience, event=event
    )


def landing(request):
    upcoming = Event.objects.filter(
        status=Event.Status.UPCOMING, event_date__gte=timezone.localdate()
    )[:3]
    return render(request, "yrc_events/landing.html", {"events": upcoming})


def auth_view(request):
    if request.user.is_authenticated:
        return redirect("home")
    mode = request.GET.get("mode", "login")
    role = request.GET.get("role", "")
    if mode not in ("login", "register"):
        mode = "login"

    if request.method == "POST":
        mode = request.POST.get("action", mode)
        if mode == "register":
            name = request.POST.get("name", "").strip()
            email = request.POST.get("email", "").strip().lower()
            password = request.POST.get("password", "")
            department = request.POST.get("department", "").strip()
            roll_number = request.POST.get("roll_number", "").strip()
            phone = request.POST.get("phone", "").strip()
            if not all((name, email, password, department, roll_number, phone)):
                messages.error(request, "All registration fields are required.")
            elif len(password) < 8:
                messages.error(request, "Password must be at least 8 characters.")
            elif not phone.isdigit() or len(phone) < 7:
                messages.error(request, "Enter a valid phone number.")
            elif User.objects.filter(email=email).exists():
                messages.error(request, "An account with this email already exists.")
            else:
                user = User.objects.create_user(
                    email=email,
                    password=password,
                    name=name,
                    department=department,
                    roll_number=roll_number,
                    phone=phone,
                    role=User.Role.STUDENT,
                )
                login(request, user)
                messages.success(request, "Welcome to YRC Events!")
                return redirect("home")
        else:
            email = request.POST.get("email", "").strip().lower()
            password = request.POST.get("password", "")
            user = authenticate(request, email=email, password=password)
            requested_role = request.POST.get("role", "")
            if user is None or user.blocked:
                messages.error(request, "Invalid email or password.")
            elif requested_role and user.role != requested_role:
                messages.error(request, "This account does not match the selected role.")
            else:
                login(request, user)
                messages.success(request, "Signed in successfully.")
                return redirect("home")
        role = request.POST.get("role", role)
    return render(request, "yrc_events/auth.html", {"mode": mode, "role": role})


@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, "You have been signed out.")
    return redirect("landing")


def home(request):
    if not request.user.is_authenticated:
        return redirect("login")
    return redirect("admin_dashboard" if request.user.role == User.Role.ADMIN else "events")


def events(request):
    category = request.GET.get("category", "All")
    items = Event.objects.all()
    if category != "All":
        items = items.filter(category=category)
    items = items.annotate(registration_count=Count("participations"))
    categories = Event.objects.order_by("category").values_list("category", flat=True).distinct()
    registered_ids = []
    if request.user.is_authenticated:
        registered_ids = Participation.objects.filter(user=request.user).values_list(
            "event_id", flat=True
        )
    return render(
        request,
        "yrc_events/events.html",
        {
            "events": items,
            "categories": categories,
            "selected": category,
            "registered_ids": registered_ids,
        },
    )


def event_detail(request, event_id):
    event = get_object_or_404(
        Event.objects.annotate(registration_count=Count("participations")), pk=event_id
    )
    participation_record = None
    if request.user.is_authenticated:
        participation_record = Participation.objects.filter(
            user=request.user, event=event
        ).first()
    return render(
        request,
        "yrc_events/event_detail.html",
        {"event": event, "participation": participation_record},
    )


@login_required
@require_POST
def participate(request, event_id):
    if request.user.role != User.Role.STUDENT:
        raise PermissionDenied
    event = get_object_or_404(Event, pk=event_id)
    participation_record = Participation.objects.filter(user=request.user, event=event).first()
    if participation_record:
        if participation_record.attendance_status != Participation.AttendanceStatus.PENDING:
            messages.error(request, "Registration cannot be cancelled after attendance is recorded.")
        else:
            participation_record.delete()
            messages.success(request, "Registration cancelled.")
        return redirect("event_detail", event_id=event.id)

    if event.is_past or event.status != Event.Status.UPCOMING:
        messages.error(request, "This event has already ended.")
    else:
        try:
            with transaction.atomic():
                if event.participations.count() >= event.capacity:
                    messages.error(request, "This event is full.")
                else:
                    Participation.objects.create(user=request.user, event=event)
                    create_notification(
                        "Registration confirmed",
                        f"You are registered for {event.title}.",
                        Notification.Audience.EVENT,
                        event,
                    )
                    messages.success(request, "You are registered successfully!")
        except IntegrityError:
            messages.error(request, "You are already registered for this event.")
    return redirect("event_detail", event_id=event.id)


@login_required
def participation(request):
    if request.user.role != User.Role.STUDENT:
        raise PermissionDenied
    rows = Participation.objects.filter(user=request.user).select_related("event")
    attended_count = rows.filter(
        attendance_status=Participation.AttendanceStatus.PRESENT
    ).count()
    return render(
        request,
        "yrc_events/participation.html",
        {"participations": rows, "attended_count": attended_count},
    )


@login_required
def alerts(request):
    if request.user.role != User.Role.STUDENT:
        raise PermissionDenied
    registered_ids = Participation.objects.filter(user=request.user).values_list(
        "event_id", flat=True
    )
    rows = Notification.objects.filter(
        Q(audience=Notification.Audience.ALL)
        | Q(audience=Notification.Audience.EVENT, event_id__in=registered_ids)
    ).distinct()
    NotificationRead.objects.bulk_create(
        [
            NotificationRead(user=request.user, notification=notification)
            for notification in rows.exclude(reads__user=request.user)
        ],
        ignore_conflicts=True,
    )
    return render(request, "yrc_events/alerts.html", {"alerts": rows})


@login_required
def profile(request):
    if request.user.role != User.Role.STUDENT:
        raise PermissionDenied
    if request.method == "POST":
        form = ProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            user = form.save(commit=False)
            password = form.cleaned_data["new_password"]
            if password:
                user.set_password(password)
            user.save()
            if password:
                from django.contrib.auth import update_session_auth_hash

                update_session_auth_hash(request, user)
            messages.success(request, "Profile updated.")
            return redirect("profile")
    else:
        form = ProfileForm(instance=request.user)
    participations = Participation.objects.filter(user=request.user)
    return render(
        request,
        "yrc_events/profile.html",
        {
            "form": form,
            "registered_count": participations.count(),
            "attended_count": participations.filter(
                attendance_status=Participation.AttendanceStatus.PRESENT
            ).count(),
        },
    )


@login_required
def feedback(request):
    if request.user.role != User.Role.STUDENT:
        raise PermissionDenied
    if request.method == "POST":
        form = FeedbackForm(request.POST)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            create_notification(
                "New student feedback",
                f"{request.user.name} submitted {item.rating}/5 feedback.",
            )
            messages.success(request, "Feedback submitted successfully.")
            return redirect("feedback")
    else:
        form = FeedbackForm()
    form.fields["event"].queryset = Event.objects.filter(
        participations__user=request.user
    ).distinct()
    rows = Feedback.objects.filter(user=request.user).select_related("event")
    average = rows.aggregate(value=Sum("rating"))["value"]
    total = rows.count()
    return render(
        request,
        "yrc_events/feedback.html",
        {
            "form": form,
            "feedback": rows,
            "total": total,
            "average": round(average / total, 1) if total else 0,
        },
    )


@coordinator_required
def admin_dashboard(request):
    total_registrations = Participation.objects.count()
    marked = Participation.objects.exclude(
        attendance_status=Participation.AttendanceStatus.PENDING
    ).count()
    present = Participation.objects.filter(
        attendance_status=Participation.AttendanceStatus.PRESENT
    ).count()
    stats = {
        "events": Event.objects.count(),
        "upcoming": Event.objects.filter(
            status=Event.Status.UPCOMING, event_date__gte=timezone.localdate()
        ).count(),
        "students": User.objects.filter(role=User.Role.STUDENT).count(),
        "registrations": total_registrations,
        "notifications": Notification.objects.count(),
        "attendance_rate": round(present * 100 / marked) if marked else 0,
    }
    event_rows = Event.objects.annotate(
        registered_count=Count("participations"),
        present_count=Count(
            "participations",
            filter=Q(participations__attendance_status=Participation.AttendanceStatus.PRESENT),
        ),
        absent_count=Count(
            "participations",
            filter=Q(participations__attendance_status=Participation.AttendanceStatus.ABSENT),
        ),
    )
    recent = Participation.objects.select_related("user", "event").order_by("-registered_at")[:5]
    return render(
        request,
        "yrc_events/admin_dashboard.html",
        {
            "stats": stats,
            "event_rows": event_rows,
            "recent": recent,
            "alerts": Notification.objects.all()[:5],
        },
    )


@coordinator_required
def export_events(request):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="yrc_events.csv"'
    writer = csv.writer(response)
    writer.writerow(
        ["Event", "Category", "Date", "Time", "Venue", "Capacity", "Registered", "Present", "Absent"]
    )
    events_with_counts = Event.objects.annotate(
        registered_count=Count("participations"),
        present_count=Count(
            "participations",
            filter=Q(participations__attendance_status=Participation.AttendanceStatus.PRESENT),
        ),
        absent_count=Count(
            "participations",
            filter=Q(participations__attendance_status=Participation.AttendanceStatus.ABSENT),
        ),
    )
    for event in events_with_counts:
        writer.writerow(
            [
                event.title,
                event.category,
                event.event_date,
                event.event_time,
                event.venue,
                event.capacity,
                event.registered_count,
                event.present_count,
                event.absent_count,
            ]
        )
    return response


@coordinator_required
def admin_events(request):
    return render(
        request, "yrc_events/admin_events.html", {"events": Event.objects.all()}
    )


@coordinator_required
def event_form(request, event_id=None):
    event = get_object_or_404(Event, pk=event_id) if event_id else None
    form = EventForm(request.POST or None, instance=event)
    if request.method == "POST" and form.is_valid():
        event = form.save()
        if event_id:
            create_notification(
                "Event updated",
                f"{event.title} has been updated. Please review the latest details.",
                Notification.Audience.EVENT,
                event,
            )
            messages.success(request, "Event updated successfully.")
        else:
            create_notification("New YRC event", f"A new event has been published: {event.title}.")
            messages.success(request, "Event created successfully.")
        return redirect("admin_events")
    return render(
        request, "yrc_events/event_form.html", {"form": form, "event": event}
    )


@coordinator_required
@require_POST
def delete_event(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    create_notification(
        "Event cancelled", f"The event '{event.title}' has been cancelled."
    )
    event.delete()
    messages.success(request, "Event deleted.")
    return redirect("admin_events")


@coordinator_required
def attendance(request, event_id=None):
    all_events = Event.objects.all()
    if event_id:
        event = get_object_or_404(Event, pk=event_id)
    else:
        selected_id = request.GET.get("event_id")
        event = all_events.filter(pk=selected_id).first() if selected_id else all_events.first()
    if not event:
        return render(
            request,
            "yrc_events/attendance.html",
            {"event": None, "events": all_events, "rows": []},
        )
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "mark_all":
            changed = Participation.objects.filter(
                event=event, attendance_status=Participation.AttendanceStatus.PENDING
            ).update(attendance_status=Participation.AttendanceStatus.PRESENT)
            if changed:
                create_notification(
                    "Attendance updated",
                    f"All unmarked students for {event.title} were marked present.",
                    Notification.Audience.EVENT,
                    event,
                )
        elif action == "clear_all":
            changed = Participation.objects.filter(event=event).exclude(
                attendance_status=Participation.AttendanceStatus.PENDING
            ).update(attendance_status=Participation.AttendanceStatus.PENDING)
            if changed:
                create_notification(
                    "Attendance cleared",
                    f"Attendance marks for {event.title} were cleared.",
                    Notification.Audience.EVENT,
                    event,
                )
        else:
            user_id = request.POST.get("user_id")
            status = request.POST.get("status")
            allowed = Participation.AttendanceStatus.values
            if user_id and status in allowed:
                changed = Participation.objects.filter(event=event, user_id=user_id).update(
                    attendance_status=status
                )
                if changed:
                    create_notification(
                        "Attendance updated",
                        f"Your attendance for {event.title} is now {status}.",
                        Notification.Audience.EVENT,
                        event,
                    )
        messages.success(request, "Attendance updated.")
        if event_id:
            return redirect("event_attendance", event_id=event.id)
        return redirect(f"{request.path}?event_id={event.id}")

    rows = Participation.objects.filter(event=event, user__blocked=False).select_related(
        "user"
    )
    if request.GET.get("export"):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="attendance_{event.id}.csv"'
        writer = csv.writer(response)
        writer.writerow(["Roll Number", "Name", "Department", "Attendance"])
        for row in rows.order_by("user__name"):
            writer.writerow(
                [row.user.roll_number, row.user.name, row.user.department, row.attendance_status]
            )
        return response
    return render(
        request,
        "yrc_events/attendance.html",
        {"event": event, "events": all_events, "rows": rows},
    )


@coordinator_required
def notify(request):
    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        message = request.POST.get("message", "").strip()
        audience = request.POST.get("audience", Notification.Audience.ALL)
        event_id = request.POST.get("event_id", "").strip()
        event = get_object_or_404(Event, pk=event_id) if audience == "event" and event_id else None
        if not title or not message:
            messages.error(request, "Title and message are required.")
        elif audience == Notification.Audience.EVENT and event is None:
            messages.error(request, "Choose a valid event for this notification.")
        elif audience not in Notification.Audience.values:
            messages.error(request, "Choose a valid audience.")
        else:
            create_notification(title, message, audience, event)
            messages.success(request, "Notification sent.")
            return redirect("notify")
    return render(
        request,
        "yrc_events/notify.html",
        {"alerts": Notification.objects.all(), "events": Event.objects.all()},
    )


@coordinator_required
def admin_feedback(request):
    rows = Feedback.objects.select_related("user", "event")
    average = rows.aggregate(value=Sum("rating"))["value"]
    total = rows.count()
    return render(
        request,
        "yrc_events/admin_feedback.html",
        {
            "feedback": rows,
            "average": round(average / total, 1) if total else 0,
            "total": total,
        },
    )


@coordinator_required
def students(request):
    rows = User.objects.filter(role=User.Role.STUDENT).annotate(
        registered_count=Count("participations", distinct=True),
        attended_count=Count(
            "participations",
            filter=Q(participations__attendance_status=Participation.AttendanceStatus.PRESENT),
            distinct=True,
        ),
    )
    return render(request, "yrc_events/students.html", {"students": rows})


@coordinator_required
@require_POST
def toggle_student(request, user_id):
    student = get_object_or_404(User, pk=user_id, role=User.Role.STUDENT)
    student.blocked = not student.blocked
    student.save(update_fields=["blocked"])
    messages.success(request, "Student account updated.")
    return redirect("students")
