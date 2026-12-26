from django.urls import path
from . import views

urlpatterns = [
    path('execute/', views.LexxerExecuteView.as_view(), name='lex-execute'),
    path('check/', views.LexxerCheckView.as_view(), name='lex-check'),
    path('format/', views.LexxerFormatView.as_view(), name='lex-format'),
]
