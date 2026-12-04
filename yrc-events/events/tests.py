from datetime import date, time, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Event, Participation


User = get_user_model()


class YRCEventsTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            email="student@example.edu",
            password="student-password-123",
            name="Riya Sharma",
            role=User.Role.STUDENT,
        )
        self.coordinator = User.objects.create_user(
            email="coordinator@example.edu",
            password="coordinator-password-123",
            name="Coordinator",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.event = Event.objects.create(
            title="Campus Health Drive",
            category="Health awareness",
            venue="Main Hall",
            event_date=date.today() + timedelta(days=2),
            event_time=time(10, 0),
            description="A campus health event.",
            capacity=2,
        )

    def test_student_can_register_and_cancel_pending_registration(self):
        self.client.force_login(self.student)
        url = reverse("participate", args=[self.event.pk])

        response = self.client.post(url)

        self.assertRedirects(response, reverse("event_detail", args=[self.event.pk]))
        registration = Participation.objects.get(user=self.student, event=self.event)
        self.assertEqual(registration.attendance_status, Participation.AttendanceStatus.PENDING)

        self.client.post(url)
        self.assertFalse(Participation.objects.filter(pk=registration.pk).exists())

    def test_student_cannot_register_when_event_is_full(self):
        other_student = User.objects.create_user(
            email="other@example.edu", password="student-password-123", name="Other student"
        )
        Participation.objects.create(user=other_student, event=self.event)
        self.client.force_login(self.student)

        self.client.post(reverse("participate", args=[self.event.pk]))

        self.assertFalse(Participation.objects.filter(user=self.student, event=self.event).exists())

    def test_coordinator_can_mark_attendance_and_export_csv(self):
        registration = Participation.objects.create(user=self.student, event=self.event)
        self.client.force_login(self.coordinator)

        response = self.client.post(
            reverse("event_attendance", args=[self.event.pk]),
            {"status": "present", "user_id": self.student.pk},
        )

        self.assertRedirects(
            response, reverse("event_attendance", args=[self.event.pk])
        )
        registration.refresh_from_db()
        self.assertEqual(registration.attendance_status, Participation.AttendanceStatus.PRESENT)

        csv_response = self.client.get(
            reverse("event_attendance", args=[self.event.pk]) + "?export=1"
        )
        self.assertEqual(csv_response["Content-Type"], "text/csv")
        self.assertIn(b"Riya Sharma", csv_response.content)

    def test_students_cannot_access_coordinator_dashboard(self):
        self.client.force_login(self.student)

        response = self.client.get(reverse("admin_dashboard"))

        self.assertEqual(response.status_code, 403)

    def test_blocked_student_session_is_logged_out(self):
        self.student.blocked = True
        self.student.save(update_fields=["blocked"])
        self.client.force_login(self.student)

        response = self.client.get(reverse("events"))

        self.assertRedirects(response, reverse("login"))
