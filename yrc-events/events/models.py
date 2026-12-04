from datetime import datetime

from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        ADMIN = "admin", "Coordinator"

    username = None
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=150)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    department = models.CharField(max_length=100, blank=True)
    year = models.CharField(max_length=40, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    roll_number = models.CharField(max_length=40, blank=True)
    blocked = models.BooleanField(default=False)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    def __str__(self):
        return self.name


class Event(models.Model):
    class Status(models.TextChoices):
        UPCOMING = "upcoming", "Upcoming"
        COMPLETED = "completed", "Completed"

    title = models.CharField(max_length=180)
    category = models.CharField(max_length=80, default="Other")
    venue = models.CharField(max_length=180)
    event_date = models.DateField()
    event_time = models.TimeField()
    description = models.TextField()
    capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)], default=100)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.UPCOMING)

    class Meta:
        ordering = ["event_date", "event_time"]

    @property
    def is_past(self):
        return timezone.localtime() > timezone.make_aware(
            datetime.combine(self.event_date, self.event_time)
        )

    def __str__(self):
        return self.title


class Participation(models.Model):
    class AttendanceStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="participations")
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="participations")
    registered_at = models.DateTimeField(default=timezone.now)
    attendance_status = models.CharField(
        max_length=10, choices=AttendanceStatus.choices, default=AttendanceStatus.PENDING
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "event"], name="unique_event_registration")
        ]
        ordering = ["event__event_date", "event__event_time"]

    @property
    def attended(self):
        return self.attendance_status == self.AttendanceStatus.PRESENT


class Notification(models.Model):
    class Audience(models.TextChoices):
        ALL = "all", "All students"
        EVENT = "event", "Event registrants"

    title = models.CharField(max_length=180)
    message = models.TextField()
    audience = models.CharField(max_length=10, choices=Audience.choices, default=Audience.ALL)
    event = models.ForeignKey(Event, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class NotificationRead(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="reads")
    read_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "notification"], name="unique_notification_read"
            )
        ]


class Feedback(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="feedback")
    event = models.ForeignKey(Event, null=True, blank=True, on_delete=models.SET_NULL)
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    message = models.TextField(max_length=1000)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
