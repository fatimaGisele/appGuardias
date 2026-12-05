from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import Escalamiento
from .services import confirmar_escalamiento

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def mis_pendientes(request):
    escalamiento = Escalamiento.objects.filter(
        usuario_notificado = request.user,
        estado= 'enviado',
        incidencia__turno__estado='perdido',
    ).exclude(incidencia__turno__in=['resuelta', 'cerrada']
    ).exclude(incidencia__turno__estado='confirmado'
    ).select_related('incidencia_turno').order_by('-pk')
    return Response([{
        'idescalamiento': e.idescalamiento,
        'idincidencia': e.incidencia_id,
        'idturno': e.incidencia.turno_id,
        'turno_nombre': e.incidencia.turno.nombre,
        'fecha_inicio': e.incidencia.turno.fecha_inicio,
        'mensaje': e.mensaje_enviado,
        'estado': e.estado,
    }for e in escalamiento])

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def confirmar(request, escalamiento_id):
    escalamiento = get_object_or_404(Escalamiento, pk=escalamiento_id, usuario_notificado=request.user)
    if escalamiento.estado == 'confirmado':
        return Response({'error': 'ya confirmaste'}, status=status.HTTP_400_BAD_REQUEST)
    if escalamiento.estado == 'pendiente':
        return Response({'error': 'Todavia no esta el aviso'}, status= status.HTTP_400_BAD_REQUEST)
    confirmar_escalamiento(escalamiento)
    return Response({'mensaje':'Confirmado, no se enviaran mas avisos'})
