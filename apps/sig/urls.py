from django.urls import path
from .views import dashboard, exportar

urlpatterns = [
    path('', dashboard, name='sig_dashboard'),
    path('exportar/<str:formato>/', exportar, name='sig_exportar'),
]