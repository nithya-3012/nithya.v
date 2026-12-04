from django import forms

from .models import Event, Feedback, User


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = [
            "title",
            "category",
            "venue",
            "event_date",
            "event_time",
            "description",
            "capacity",
            "status",
        ]
        widgets = {
            "event_date": forms.DateInput(attrs={"type": "date"}),
            "event_time": forms.TimeInput(attrs={"type": "time"}),
            "description": forms.Textarea(attrs={"rows": 4}),
        }


class FeedbackForm(forms.ModelForm):
    class Meta:
        model = Feedback
        fields = ["event", "rating", "message"]
        widgets = {
            "rating": forms.Select(
                choices=[
                    (5, "5 - Excellent"),
                    (4, "4 - Very good"),
                    (3, "3 - Good"),
                    (2, "2 - Needs improvement"),
                    (1, "1 - Poor"),
                ]
            ),
            "message": forms.Textarea(attrs={"rows": 4, "minlength": 5}),
        }


class ProfileForm(forms.ModelForm):
    new_password = forms.CharField(
        required=False,
        min_length=8,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = User
        fields = ["name", "department", "year", "phone"]
