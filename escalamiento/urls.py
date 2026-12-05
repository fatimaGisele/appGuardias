from django.urls import path
from .views import mis_pendientes, confirmar

urlpatterns = [
    path('mis_pendientes/', mis_pendientes, name='escalamiento-pendientes'),
    path('<int:escalamiento_id>/confirmar/', confirmar, name='escalamiento-confirmar'),
]