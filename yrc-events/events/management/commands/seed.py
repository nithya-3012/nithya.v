from datetime import date, time, timedelta

from django.core.management.base import BaseCommand

from events.models import Event, User


class Command(BaseCommand):
    help = "Create the coordinator account and sample YRC events."

    def handle(self, *args, **options):
        User.objects.get_or_create(
            email="admin@yrc.com",
            defaults={
                "name": "YRC Coordinator",
                "role": User.Role.ADMIN,
                "is_staff": True,
                "is_superuser": True,
                "password": "unused",
            },
        )
        coordinator = User.objects.get(email="admin@yrc.com")
        if not coordinator.has_usable_password() or coordinator.password == "unused":
            coordinator.set_password("Admin@123")
            coordinator.save(update_fields=["password"])

        if not Event.objects.exists():
            today = date.today()
            Event.objects.bulk_create(
                [
                    Event(
                        title="Blood Donation Drive",
                        category="Blood donation",
                        venue="Central Auditorium",
                        event_date=today + timedelta(days=9),
                        event_time=time(9, 0),
                        description="Join a campus blood donation drive with the city blood bank.",
                        capacity=120,
                    ),
                    Event(
                        title="Community Cleanup",
                        category="Community service",
                        venue="Campus and nearby community",
                        event_date=today + timedelta(days=17),
                        event_time=time(7, 0),
                        description="Volunteer with YRC to help create a cleaner, healthier community.",
                        capacity=80,
                    ),
                    Event(
                        title="First Aid Workshop",
                        category="Health awareness",
                        venue="YRC Seminar Hall",
                        event_date=today + timedelta(days=25),
                        event_time=time(10, 30),
                        description="Build practical first aid skills with certified volunteers.",
                        capacity=60,
                    ),
                ]
            )
        self.stdout.write(self.style.SUCCESS("YRC coordinator and sample events are ready."))
