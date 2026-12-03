from django.utils import timezone
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.decorators import api_view, permission_classes, action
from rest_framework import status, viewsets
from .serializers import TurnoSerializer, TurnoCreateSerializer, TurnoListSerializer
from .models import Turno
from .scheduler import programar_notificaciones_turno, cancelar_notificaciones_turno
from .services import notificar_turno_perdido
from guardiasServer.permissions import EsJefe
from calendario.services import sincronizar_evento_turno, cancelar_evento_google
from datetime import timedelta
# Create your views here.
VENTANA_CHECKIN_ANTES = timedelta(minutes=30)
class TurnoView(viewsets.ModelViewSet):
    queryset = Turno.objects.all()
    serializer_class = TurnoSerializer

    def get_permissions(self): #solo los jefecitos pueden crear el turno y asignar 
        if self.action in ('create', 'update', 'partial_update', 'destroy', 'marcar_perdido'):
            return [EsJefe()] 
        return [IsAuthenticated()]
    
    def get_serializer_class(self):
        if self.action == 'list':
            return TurnoListSerializer
        elif self.action == 'create':
            return TurnoCreateSerializer
        return TurnoSerializer

    def perform_update(self, serializer): #mantiene el evento de google 
        turno = serializer.save()
        sincronizar_evento_turno(turno)
        cancelar_notificaciones_turno(turno.idturno)
        programar_notificaciones_turno(turno)

    def perform_destroy(self, instance): #cancela el evento de google
        cancelar_evento_google(instance.idturno)
        cancelar_evento_google(instance)
        instance.delete()
    
    #'POST'
    def create(self, request):
        serializer = TurnoCreateSerializer(
            data=request.data,
            context = {'request': request}
            )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
  #list turnos activos
    def list(self, request): 
        turnos = self.queryset.all()
        estado = request.query_params.get('estado', None)
        usuario = request.query_params.get('usuario', None)
        
        if estado:
            turnos = turnos.filter(estado=estado)
        if usuario:
            turnos = turnos.filter(usuario_asignado=usuario)

        serializer = self.get_serializer(turnos, many=True)
        return Response(serializer.data)
    
   #list turnos activos del dia
    @action(detail=False, methods=['get'], url_path='activos_hoy')
    def activos_hoy(self, request):
        hoy = timezone.localdate()
        turnos = self.queryset.filter(
            fecha_inicio__date=hoy,
            estado='activo'
        )
        serializer = self.get_serializer(turnos, many=True)
        return Response(serializer.data)


### REVISAAAAAAR AHHHHHH
    #TURNO PERDIDO y creacion de una incidencia
    @action(detail=True, methods=['post'], url_path='marcar_perdido')
    def marcar_perdido(self, request, pk=None):
        turno = get_object_or_404(Turno, pk=pk)

        if turno.estado != 'programado':
            return Response(
                {'error': 'Solo se pueden marcar como perdidos turnos programados'},
                status=status.HTTP_400_BAD_REQUEST
            )
        turno.estado = 'perdido'
        turno.save() 

        incidencia = notificar_turno_perdido(turno)
            
        return Response({
            'mensaje': 'Turno marcado como perdido',
            'turno': TurnoSerializer(turno).data,
            'incidencia_id': incidencia.idincidencia
        })

    @action(detail=False, methods=['get'], url_path='mis-turnos')
    def mis_turnos(self, request):
        turnos = Turno.objects.filter(
            usuario_asignado = request.user
        ).order_by('fecha_inicio')
        serializer = TurnoListSerializer(turnos, many=True)
        return Response(serializer.data)
    
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def checkin(request, turno_id):
    try:
        turno = Turno.objects.get(
            idturno=turno_id,
            usuario_asignado=request.user,  
            estado='programado'
        )
    except Turno.DoesNotExist:
        return Response({'error': 'Turno no encontrado o ya procesado'}, status=status.HTTP_404_NOT_FOUND)

    if timezone.now() < turno.fecha_inicio - VENTANA_CHECKIN_ANTES:
        minutos = int(VENTANA_CHECKIN_ANTES.total_seconds() // 60)
        return Response({'error': f'El check-in se habilita {minutos} minutos antes del inicio del turno'}, 
                        status=status.HTTP_400_BAD_REQUEST)
    
    turno.estado = 'activo'
    turno.save()

    return Response({'mensaje': 'Check-in realizado correctamente'}, status=status.HTTP_200_OK)
        
