import logging
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from guardiasServer.fechas import formato_fecha
from guardiasServer.notificaciones.services import enviar_push, enviar_whatsapp, enviar_email
from .models import Escalamiento

logger = logging.getLogger(__name__)

def _ahora():
    return timezone.now()


def _paso():
    return timedelta(minutes=settings.ESCALAMIENTO_PASO_MINUTOS)


def programar_cascada(incidencia, jefes):
    turno = incidencia.turno
    guardia = turno.usuario_asignado
    nombre_guardia = f'{guardia.nombre} {guardia.apellido}' if guardia else 'sin asignar'
    inicio = _ahora()
    escalamientos = []
    for k, usuario_grupo in enumerate(jefes):
        escalamientos.append(Escalamiento.objects.create(
            incidencia = incidencia,
            usuario_notificado = usuario_grupo.usuario,
            nivel = usuario_grupo.prioridad,
            tipo_notificacion = 'push',
            estado = 'pendiente',
            mensaje_enviado = f'El responsable {nombre_guardia} no se presentó a su turno {turno.nombre}.',
            paso = 0,
            proximo_aviso = inicio + k * 2 * _paso(),
        ))
    return escalamientos


def _cascada_vigente(escalamiento, ahora):
    turno = escalamiento.incidencia.turno
    if turno.estado != 'perdido' or turno.fecha_fin <= ahora:
        return False  # lo tomo un relevo, o el turno ya termino
    if escalamiento.incidencia.estado in ('resuelta', 'cerrada'):
        return False
    return not Escalamiento.objects.filter(incidencia=escalamiento.incidencia, estado='confirmado').exists()


def _textos(escalamiento):
    turno = escalamiento.incidencia.turno
    guardia = turno.usuario_asignado
    nombre = f'{guardia.nombre} {guardia.apellido}' if guardia else 'sin asignar'
    inicio = formato_fecha(turno.fecha_inicio)
    push = ('Turno perdido', f'{nombre} no se presentó a "{turno.nombre}" ({inicio}).')
    whatsapp = (
        f'*Turno perdido*\n'
        f'Guardia: {nombre}\n'
        f'Turno: {turno.nombre}\n'
        f'Hora inicio: {inicio}\n'
        f'Por favor tome las medidas necesarias y confirme desde la app con "Enterado".'
    )
    email = (
        f'Turno perdido: {turno.nombre}\n\n'
        f'El guardia {nombre} no se presentó al turno {turno.nombre}.\n'
        f'Hora de inicio: {inicio}\n\n'
        f'Confirme desde la app con "Enterado" para detener los avisos.'
    )
    return push, whatsapp, email


def _enviar_push(e):
    (titulo, cuerpo), _, _ = _textos(e)
    datos = {'tipo': 'turno_perdido', 'escalamiento_id': e.pk, 'incidencia_id': e.incidencia_id,
             'turno_id': e.incidencia.turno_id}
    return enviar_push(e.usuario_notificado, titulo, cuerpo, escalamiento=e, datos=datos)


def _enviar_whatsapp_y_email(e):
    _, whatsapp, email = _textos(e)
    ok_wa = enviar_whatsapp(e.usuario_notificado, whatsapp, e)
    ok_mail = enviar_email(e.usuario_notificado, 'Turno perdido', email, escalamiento=e)
    return ok_wa or ok_mail


def _procesar_uno(pk):
    with transaction.atomic():
        e = (Escalamiento.objects.select_for_update()
             .select_related('incidencia__turno__usuario_asignado', 'usuario_notificado').get(pk=pk))
        ahora = _ahora()
        if e.proximo_aviso is None or e.proximo_aviso > ahora:
            return  # otro proceso ya lo atendio

        if not _cascada_vigente(e, ahora):
            e.proximo_aviso = None
            e.save(update_fields=['proximo_aviso'])
            return

        if e.paso == 0:
            ok_push = _enviar_push(e)
            e.paso = 1
            if ok_push:
                e.estado = 'enviado'
                e.proximo_aviso = ahora + _paso()
                e.save()
                return
        ok = _enviar_whatsapp_y_email(e)
        e.paso = 2
        e.proximo_aviso = None
        e.tipo_notificacion = 'push, whatsapp, email'
        e.estado = 'enviado' if (ok or e.estado == 'enviado') else 'fallido'
        e.save()


def procesar_escalamientos():
    vencidos = list(
        Escalamiento.objects.filter(proximo_aviso__isnull=False, proximo_aviso__lte=_ahora())
        .order_by('proximo_aviso').values_list('pk', flat=True)
    )
    for pk in vencidos:
        try:
            _procesar_uno(pk)
        except Exception:
            logger.exception('Error procesando el escalamiento %s', pk)


def confirmar_escalamiento(escalamiento):
    escalamiento.estado = 'confirmado'
    escalamiento.fecha_respuesta = _ahora()
    escalamiento.proximo_aviso = None
    escalamiento.save()
    Escalamiento.objects.filter(
        incidencia=escalamiento.incidencia, proximo_aviso__isnull=False
    ).update(proximo_aviso=None)