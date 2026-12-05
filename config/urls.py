"""URLs raíz del proyecto."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    # Dos paneles de moderación independientes (mismo código, distinto mercado).
    path("moderar/", include(("raffles.mod_urls", "mod"), namespace="mod"), {"market": "cl"}),
    path("usdt/moderar/", include(("raffles.mod_urls", "mod"), namespace="mod_usdt"), {"market": "usdt"}),
    path("api/", include("raffles.urls")),
    path("", include("raffles.web_urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
