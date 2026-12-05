from django.contrib import admin
from django.urls import include, path
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)


urlpatterns = [
    path('admin/', admin.site.urls),
    path('auth/', include('myauth.urls')),
    path('rol/', include('rol.urls')),
    path('usuarios/', include('usuario.urls')),
    path('turnos/', include('turno.urls')),
    path('incidencias/', include('incidencia.urls')),
    path('relevos/', include('relevo.urls')),  
    path('calendario/', include('calendario.urls')), 
    path('grupo_escalamiento/', include('grupo_escalamiento.urls')),
    path('usuario_grupo/', include('usuario_grupo.urls')),
    path('token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),  
    path('vacaciones/', include('vacacion.urls')),
    path('escalamiento/', include('escalamiento.urls'))
]
