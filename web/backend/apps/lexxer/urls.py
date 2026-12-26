from django.urls import path
from . import views

urlpatterns = [
    path('compile/', views.LexxerCompileView.as_view(), name='lex-compile'),
    path('execute/', views.LexxerCompileView.as_view(), name='lex-execute'),  # its old name
    path('run/', views.LexxerRunView.as_view(), name='lex-run'),
    path('run/<uuid:run>/answer/', views.LexxerAnswerView.as_view(), name='lex-answer'),
    path('check/', views.LexxerCheckView.as_view(), name='lex-check'),
    path('format/', views.LexxerFormatView.as_view(), name='lex-format'),
]
