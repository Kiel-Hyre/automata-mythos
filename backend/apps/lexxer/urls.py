from django.urls import path
from . import views

urlpatterns = [
    path('compile/', views.LexxerCompileView.as_view(), name='lex-compile'),
    path('execute/', views.LexxerCompileView.as_view(), name='lex-execute'),  # its old name
    path('check/', views.LexxerCheckView.as_view(), name='lex-check'),
    path('format/', views.LexxerFormatView.as_view(), name='lex-format'),
]
