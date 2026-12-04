def site_context(request):
    unread_count = 0
    if request.user.is_authenticated and request.user.role == "student":
        from django.db.models import Q

        from .models import Notification, Participation

        registered_event_ids = Participation.objects.filter(
            user=request.user
        ).values_list("event_id", flat=True)
        visible_notifications = Notification.objects.filter(
            Q(audience=Notification.Audience.ALL)
            | Q(audience=Notification.Audience.EVENT, event_id__in=registered_event_ids)
        )
        unread_count = visible_notifications.exclude(
            reads__user=request.user
        ).count()
    return {"unread_alerts": unread_count, "current_user": request.user}
