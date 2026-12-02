# -*- encoding: utf-8 -*-
"""
Copyright (c) 2019 - present AppSeed.us
"""

from django.contrib import admin
from django.urls import path, include  # add this

urlpatterns = [
    path('admin/', admin.site.urls),          # Django admin route
    path("", include("authentication.urls")), # Auth routes - login / register
    # path("", include("app.urls")),             # UI Kits Html files
    path("", include("docmanag.urls")) ,
    path("", include("managers.urls")) ,
    path("hr/", include("hr_decisions.urls")),
    path('api/v1/', include('api.urls')),

]

# Serve uploaded media files (demo deploy): django's static() helper is a
# no-op when DEBUG=False, and Whitenoise only covers staticfiles, so uploads
# under MEDIA_ROOT need an explicit route on Render's free tier.
from django.conf import settings
from django.urls import re_path
from django.views.static import serve as media_serve
from django.views.generic import RedirectView

urlpatterns += [
    path('favicon.ico', RedirectView.as_view(url='/static/assets/img/AdminLTELogo.png', permanent=True)),
    re_path(r'^media/(?P<path>.*)$', media_serve, {'document_root': settings.MEDIA_ROOT}),
]
