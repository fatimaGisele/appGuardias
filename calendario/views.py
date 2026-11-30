import json
from django.shortcuts import redirect
from rest_framework.decorators import api_view, authentication_classes, permission_classes, action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status, viewsets
from .services import get_flow
from django.conf import settings
import logging
from django.core import signing
from guardiasServer.permissions import EsJefe
from .models import Calendario
from .serializers import CalendarioSerializer, CalendarioCreateSerializer

logger = logging.getLogger(__name__)

STATE_SALT = 'google-oauth-state'
STATE_MAX_EDAD = 600

class CalendarioView(viewsets.ModelViewSet):
    queryset = Calendario.objects.all()
    serializer_class = CalendarioSerializer

    def get_permissions(self):
        if self.action in ('list','retrieve', 'estado_conexion'):
            return [IsAuthenticated()]
        return [EsJefe()]
    
    def get_serializer_class(self):
        if self.action == 'create':
            return CalendarioCreateSerializer
        return CalendarioSerializer
    
    def create(self, request):
        serializer = CalendarioCreateSerializer(data = request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status= status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['get'], url_path='conectar')
    def conectar_google(self, request, pk = None):
        calendario = self.get_object()
        flow = get_flow()
        state = signing.dumps(
            {'c': calendario.idcalendario, 'u': request.user.idusuario},
            salt= STATE_SALT
        )
        auth_url, _ = flow.authorization_url(
            access_type = 'offline',
            include_granted_scopes = 'true',
            promp = 'consent',
            state = state
        ) 
        return Response({'auth_url': auth_url})

    @action(detail=True, methods=['post'], url_path='desconectar')
    def desconectar_google(self, request, pk=None):
        calendario = self.get_object()
        calendario.config_api = None
        calendario.tipo_calendario = ''
        calendario.activo = False
        calendario.save()
        return Response({'mensaje': 'Google Calendar desconectado correctamente'})

    @action(detail=True, methods=['get'], url_path='estado')
    def estado_conexion(self, request, pk=None):
        calendario = self.get_object()
        conectado = bool(calendario.config_api)
        return Response({
                'calendario': calendario.nombre,
                'conectado': conectado,
                'tipo': calendario.tipo_calendario if conectado else None,
            })




@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def google_oauth_callback(request):
    code = request.GET.get('code')
    state = request.GET.get('state')

    if not code or not state:
        return Response({'error': 'Parámetros inválidos'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        datos = signing.loads(state, salt= STATE_SALT, max_age= STATE_MAX_EDAD)
        calendario = Calendario.objects.get(idcalendario=datos['c'])
    except (signing.BadSignature, KeyError, Calendario.DoesNotExist):
        return Response({'error': 'Solicitud invalida o vencida. Inicia la conexion de nuevo.'},status=status.HTTP_400_BAD_REQUEST)

    flow = get_flow()
    
    try:
        flow.fetch_token(code=code)
    except Exception as e:
        logger.error(f"Google rechazo el codigo de autorizacion: {e}")
        return Response({'error': 'Google rechazo el codigo de autorizacion. Inicia la conexion de nuevo.'},
                        status=status.HTTP_400_BAD_REQUEST)
    creds = flow.credentials

    if not creds.refresh_token:
            return Response({'error': 'Google no entrego el refresh_token. Quita el acceso de esta app en '
                                    'https://myaccount.google.com/permissions y vuelve a conectar.'},
                            status=status.HTTP_400_BAD_REQUEST)
    # Guardamos el token en configuracion_api 
    calendario.tipo_calendario = 'google'
    calendario.config_api = json.dumps({
        'token': creds.token,
        'refresh_token': creds.refresh_token,
        'client_id': creds.client_id,
        'client_secret': creds.client_secret,
        'expiry': creds.expiry.isoformat() if creds.expiry else None,
    })
    calendario.activo = True
    calendario.save()

    return Response({'mensaje': 'Google Calendar conectado correctamente'})