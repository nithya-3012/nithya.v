from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect


class BlockedAccountMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and request.user.blocked:
            logout(request)
            messages.error(request, "Your account has been blocked. Contact the coordinator.")
            return redirect("login")
        return self.get_response(request)
