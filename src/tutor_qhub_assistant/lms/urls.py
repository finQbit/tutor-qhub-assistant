"""Include these URLs from the LMS root URL configuration when enabling the app."""

from django.urls import path

from .views import chat

app_name = "qhub_assistant"
urlpatterns = [path("api/qhub-assistant/v1/chat", chat, name="chat")]
