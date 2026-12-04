from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Event, Feedback, Notification, Participation, User


@admin.register(User)
class YRCUserAdmin(UserAdmin):
    ordering = ["email"]
    list_display = ["email", "name", "role", "department", "blocked"]
    search_fields = ["email", "name", "roll_number"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("name", "department", "year", "phone", "roll_number")}),
        ("Permissions", {"fields": ("role", "blocked", "is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "name", "password1", "password2")}),
    )
    filter_horizontal = ["groups", "user_permissions"]


admin.site.register(Event)
admin.site.register(Participation)
admin.site.register(Notification)
admin.site.register(Feedback)
