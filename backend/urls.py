from django.contrib import admin
from django.urls import path, re_path, include
from django.views.generic import TemplateView
from django.views.decorators.cache import never_cache

urlpatterns = [
    path('admin/', admin.site.urls),
    path('base/', include(('backend.base.urls', 'base'), namespace='base')),
    path('api/lexxer/', include('backend.apps.lexxer.urls')),
]


# The page handles every other address. A missing file or API stays a 404.
urlpatterns += [
    re_path('^(?!api/|static/)', never_cache(TemplateView.as_view(template_name='index.html'))),
]
