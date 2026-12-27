from django.urls import path
from .views import dashboard, exportar

urlpatterns = [
    path('', dashboard, name='sad_dashboard'),
    path('exportar/<str:formato>/', exportar, name='sad_exportar'),
]