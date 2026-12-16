"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path, re_path


def spa_index(request):
    index_path = settings.FRONTEND_DIST / 'index.html'
    if index_path.exists():
        return HttpResponse(index_path.read_text(encoding='utf-8'), content_type='text/html')
    return HttpResponse(
        'Weather-Aware Truck Routing API is running. Start the React frontend or build frontend/dist.',
        content_type='text/plain',
    )


urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('routing.urls')),
    re_path(r'^(?!api/|admin/|static/).*$', spa_index),
]
