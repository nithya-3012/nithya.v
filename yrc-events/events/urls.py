from django.urls import path

from . import views


urlpatterns = [
    path("", views.landing, name="landing"),
    path("home/", views.home, name="home"),
    path("auth/", views.auth_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("events/", views.events, name="events"),
    path("events/<int:event_id>/", views.event_detail, name="event_detail"),
    path("events/<int:event_id>/participate/", views.participate, name="participate"),
    path("participation/", views.participation, name="participation"),
    path("alerts/", views.alerts, name="alerts"),
    path("profile/", views.profile, name="profile"),
    path("feedback/", views.feedback, name="feedback"),
    path("coordinator/", views.admin_dashboard, name="admin_dashboard"),
    path("coordinator/events/", views.admin_events, name="admin_events"),
    path("coordinator/events/new/", views.event_form, name="event_new"),
    path("coordinator/events/<int:event_id>/edit/", views.event_form, name="event_edit"),
    path("coordinator/events/<int:event_id>/delete/", views.delete_event, name="delete_event"),
    path("coordinator/export/events.csv", views.export_events, name="export_events"),
    path("coordinator/attendance/", views.attendance, name="attendance"),
    path(
        "coordinator/events/<int:event_id>/attendance/",
        views.attendance,
        name="event_attendance",
    ),
    path("coordinator/notify/", views.notify, name="notify"),
    path("coordinator/feedback/", views.admin_feedback, name="admin_feedback"),
    path("coordinator/students/", views.students, name="students"),
    path(
        "coordinator/students/<int:user_id>/toggle/",
        views.toggle_student,
        name="toggle_student",
    ),
]
