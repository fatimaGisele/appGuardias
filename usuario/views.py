from django.shortcuts import get_object_or_404
from rest_framework.decorators import action, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status, viewsets
from .serializers import UserSerializer, CreateUserSerializer, ChangePasswordSerializer, UpdateUserSerializer
from .models import Usuario
from turno.models import Turno
from guardiasServer.permissions import EsJefe, es_jefe, es_lider
import bcrypt
import secrets
from rest_framework.throttling import UserRateThrottle
from rest_framework_simplejwt.tokens import RefreshToken

MIN_CARACT_PASS = 8
ALFABETO_TEMPORAL = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'

class PasswordThrottle(UserRateThrottle):
    scope = 'password'  


def generar_password_temporal(largo=10):
    while True:
        clave = ''.join(secrets.choice(ALFABETO_TEMPORAL) for _ in range(largo))
        if any(c.isdigit() for c in clave) and any(c.isupper() for c in clave) and any(c.islower() for c in clave):
            return clave
# Create your views here.
class UserView(viewsets.ModelViewSet):
    queryset = Usuario.objects.all()
    serializer_class = UserSerializer 

    def get_permissions(self):
        # lectura, token FCM y estadisticas: cualquier usuario autenticado
        if self.action in ('list', 'retrieve', 'guardar_fcm_token', 'estadisticas_equipo', 'cambiar_password'):
            return [IsAuthenticated()]
        # editar: jefe, o el propio usuario (con campos limitados, ver update)
        if self.action in ('update', 'partial_update'):
            return [IsAuthenticated()]
        # crear y desactivar usuarios: solo lider o encargado
        return [EsJefe()]
    
    def get_serializer_class(self):
        if self.action == 'list':
            return UserSerializer
        elif self.action == 'create':
            return CreateUserSerializer
        elif self.action in ['update', 'partial_update']:
            return UpdateUserSerializer
        return ChangePasswordSerializer
    
    #GET
    def list(self, request):
        usuario = self.queryset.filter(activo=True) #estado true es igual a activo
        serializer = self.get_serializer(usuario, many=True)
        return Response(serializer.data)
    
    #filtra x id
    def retrieve(self, request, pk=None):
        usuario = get_object_or_404(Usuario, pk=pk)
        serializer = UserSerializer(usuario) #self.get_serializer(usuario)
        return Response(serializer.data)
            
    def create(self, request):
        serializer = CreateUserSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        # solo un lider puede crear a otro lider
        if serializer.validated_data['rol_id'].nombre.lower() == 'lider' and not es_lider(request.user):
            return Response({'error': 'Solo un lider puede crear otro lider'},
                            status=status.HTTP_403_FORBIDDEN)
        usuario = serializer.save()
        return Response(UserSerializer(usuario).data, status=status.HTTP_201_CREATED)
    
    def update(self, request, pk=None, **kwargs):
        usuario = get_object_or_404(Usuario, pk=pk)
        jefe = es_jefe(request.user)
        if not jefe and usuario.pk != request.user.pk:
            return Response({'error':' No tienes los permisos necesarios'}, status=status.HTTP_403_FORBIDDEN)
        if usuario.rol.nombre.lower() == 'lider' and not es_lider(request.user) and usuario.pk != request.user.pk:
            return Response({'error':' No tienes los permisos necesarios'}, status=status.HTTP_403_FORBIDDEN)
        data = request.data
        if not jefe:
            permitidos = ('nombre', 'apellido', 'telefono')
            data = {k: v for k, v in request.data.items() if k in permitidos}
        serializer = self.get_serializer(usuario, data=data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(UserSerializer(usuario).data)
    
    
    def destroy(self, request, pk=None):
        usuario = get_object_or_404(Usuario, pk=pk)
        if usuario.pk == request.user.pk:
            return Response({'error': 'No podes desactivar tu propio usuario'},
                            status=status.HTTP_403_FORBIDDEN)
        usuario.activo = False
        usuario.save()
        return Response(status=status.HTTP_204_NO_CONTENT)
     

    @action(detail=False, methods=['post'], url_path='fcm-token')
    def guardar_fcm_token(self, request):
        token =  request.data.get('token')
        if not token:
            return Response({'error':'Token requerido'}, status=status.HTTP_400_BAD_REQUEST)     
        request.user.fcm_token = token
        request.user.save()
        return Response({'mesagge':'Token guardado'})


    #cambio de clave x el user
    @action(detail=False, methods=['post'], url_path='cambiar-password', throttle_classes=[PasswordThrottle])
    def cambiar_password(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        vieja = serializer.validated_data['vieja_password']
        nueva = serializer.validated_data['new_password']
        usuario = request.user
        try:
            vieja_ok = bcrypt.checkpw(vieja.encode('utf-8'), usuario.password.encode('utf-8'))
        except ValueError:
            vieja_ok = False
        if not vieja_ok:
            return Response({'vieja_password': ['La contraseña actual es incorrecta']},
                            status=status.HTTP_400_BAD_REQUEST)
        if len(nueva) < MIN_CARACT_PASS:
            return Response({'new_password': [f'Debe tener al menos {MIN_CARACT_PASS} caracteres']},
                            status=status.HTTP_400_BAD_REQUEST)
        if nueva == vieja:
            return Response({'new_password': ['La contraseña nueva debe ser distinta de la actual']},
                            status=status.HTTP_400_BAD_REQUEST)
        usuario.password = bcrypt.hashpw(nueva.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        usuario.debe_cambiar_password = False
        usuario.save()
        return Response({'mensaje': 'Contraseña actualizada'})

    # EL jefecamba una clave temporal a otro user
    @action(detail=True, methods=['post'], url_path='restablecer-password', throttle_classes=[PasswordThrottle])
    def restablecer_password(self, request, pk=None):
        usuario = get_object_or_404(Usuario, pk=pk)
        if usuario.pk == request.user.pk:
            return Response({'error': 'Para cambiar tu propia contraseña usa "Cambiar contraseña"'},
                            status=status.HTTP_400_BAD_REQUEST)
        # solo un lider puede restablecer la clave de otro lider
        if usuario.rol.nombre.lower() == 'lider' and not es_lider(request.user):
            return Response({'error': 'Solo un lider puede restablecer la contraseña de otro lider'},
                            status=status.HTTP_403_FORBIDDEN)
        temporal = generar_password_temporal()
        usuario.password = bcrypt.hashpw(temporal.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        usuario.debe_cambiar_password = True
        usuario.save()
        # la clave temporal se muestra una sola vez, solo en esta respuesta
        return Response({
            'password_temporal': temporal,
            'mensaje': 'Contraseña restablecida. La persona deberá cambiarla al ingresar.',
        })

    @action(detail=False, methods=['get'], url_path='estadisticas', permission_classes=[IsAuthenticated])
    def estadisticas_equipo(self, request):
        usuario = Usuario.objects.filter(activo = True)
        resultado = []
        for u in usuario:
            turnos = Turno.objects.filter(usuario_asignado=u)
            resultado.append({
                'idusuario':u.idusuario,
                'nombre': u.nombre,
                'apellido': u.apellido,
                'rol': u.rol.nombre,
                'total': turnos.count(),
                'cubiertas': turnos.filter(estado='completado').count(),
                'activas': turnos.filter(estado='activo').count(),
                'perdidas': turnos.filter(estado='perdido').count(),
                'programadas': turnos.filter(estado='programado').count(),
            })
        return Response(resultado)

    


