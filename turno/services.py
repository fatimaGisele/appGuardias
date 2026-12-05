from incidencia.models import Incidencia
from usuario_grupo.models import Usuario_grupo
from relevo.models import Relevo
from guardiasServer.notificaciones.services import enviar_push, enviar_msj_usuario, enviar_email
from django.utils import timezone
from guardiasServer.fechas import formato_fecha
from escalamiento.services import programar_cascada, procesar_escalamientos



def notificar_turno_perdido(turno):
    guardia = turno.usuario_asignado
    nombre_guardia = f'{guardia.nombre} {guardia.apellido}' if guardia else 'sin asignar'
    #se crea la incidencia
    incidencia = Incidencia.objects.create(
        turno = turno,
        titulo = f"turno perdido: {turno.nombre}",
        descripcion = f"La guardia no fue tomada por: {nombre_guardia}",
        gravedad = 'alta',
        estado = 'abierta',
        fecha_ocurrencia = timezone.now()
    )
    if turno.grupo_escalamiento:
        encargados = Usuario_grupo.objects.filter(
            grupo_escalamiento = turno.grupo_escalamiento,
            activo = True
        ).select_related('usuario').order_by('prioridad')
        programar_cascada(incidencia, encargados)
    notificar_relevo(turno)
    procesar_escalamientos()
    return incidencia


#se notifica al relevo 
def notificar_relevo(turno):
    relevo = Relevo.objects.filter(
        turno_origen = turno,
        estado = 'solicitado'
    ).select_related('usuario_destino').first()
    if not relevo:
        return
    destino = relevo.usuario_destino
    inicio = formato_fecha(turno.fecha_inicio)
    mensaje = (
        f'*Guardia disponible*\n'
        f'El turno *{turno.nombre}* quedó sin cobertura.\n'
        f'Fecha: {inicio}\n'
        f'Podés aceptar o rechazar el turno desde la app.'
    )
    mensaje_email = (
            f'Turno sin cobertura: {turno.nombre}\n\n'
            f'El turno {turno.nombre}quedó sin cobertura.\n '
            f'Hora de inicio: {inicio}\n'
            f'Podés aceptar o rechazar el turno desde la app.'
        )
    datos = {'tipo': 'relevo_disponible', 'relevo_id': relevo.pk, 'turno_id': turno.pk}
    enviar_push(destino, 'Guardia disponible', f'El turno "{turno.nombre}" quedó sin cobertura ({inicio}).',relevo=relevo, datos=datos)
    enviar_msj_usuario(destino, mensaje, relevo=relevo)
    enviar_email(destino, 'turno perdido', mensaje_email, relevo=relevo)


