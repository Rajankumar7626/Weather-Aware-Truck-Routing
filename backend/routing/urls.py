from django.urls import path
from . import views

urlpatterns = [
    path("health/", views.health_check, name="health_check"),
    path("geocode/suggest/", views.geocode_suggest, name="geocode_suggest"),
    path("routes/analyze/", views.analyze_routes, name="analyze_routes"),
]
