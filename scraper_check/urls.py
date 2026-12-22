from django.urls import path

from . import views

app_name = "scraper_check"

urlpatterns = [path("human/", views.human, name="human")]
