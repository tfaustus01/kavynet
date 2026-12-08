from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include

from website import views

urlpatterns = [
    path('admin/profile/', views.admin_profile, name='admin_profile'),
    path('admin/', admin.site.urls),
    path('i18n/', include('django.conf.urls.i18n')),
    path('', include('website.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)