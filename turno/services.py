from incidencia.models import Incidencia
from escalamiento.models import Escalamiento
from usuario_grupo.models import Usuario_grupo
from relevo.models import Relevo
from guardiasServer.notificaciones.services import enviar_whatsapp, enviar_msj_usuario, enviar_email
from django.utils import timezone
from guardiasServer.fechas import formato_fecha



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

    # se busca a los encargados del grupo de escalamiento del turno 
    if not turno.grupo_escalamiento:
        return incidencia
    encargados = Usuario_grupo.objects.filter(
        grupo_escalamiento = turno.grupo_escalamiento,
        activo = True
    ).select_related('usuario').order_by('prioridad')

    for usuario_grupo in encargados:
        jefecito = usuario_grupo.usuario
        #se crea el escalamiento ahhhhh!!!
        escalamiento = Escalamiento.objects.create(
            incidencia = incidencia,
            usuario_notificado = jefecito,
            nivel = usuario_grupo.prioridad,
            tipo_notificacion = 'msj whatsapp',
            estado = 'pendiente',
            mensaje_enviado=f'El responsable {nombre_guardia} no se presentó a su turno {turno.nombre}.',
            fecha_escalamiento = timezone.now() 
        )

    # se envia el msj dd whatsapp

        mensaje = (
            f'*Turno perdido*\n'
            f'Guardia: {nombre_guardia} \n'
            f'Turno: {turno.nombre}\n'
            f'Hora inicio: {formato_fecha(turno.fecha_inicio)}\n'
            f'Por favor tome las medidas necesarias.'
        )

    # se envia email
        mensaje_email = (
            f'Turno perdido: {turno.nombre}\n\n'
            f'El guardia {nombre_guardia}  '
            f'no se presentó al turno {turno.nombre}.\n'
            f'Hora de inicio: {formato_fecha(turno.fecha_inicio)}'
        )

        enviado = enviar_whatsapp(jefecito, mensaje, escalamiento)
        enviar_email(jefecito, 'turno perdido', mensaje_email)
        escalamiento.estado = 'enviado' if enviado else 'fallido'
        escalamiento.save()
    notificar_relevo(turno)
    return incidencia


#se notifica al relevo 
def notificar_relevo(turno):
    relevo = Relevo.objects.filter(
        turno_origen = turno,
        estado = 'solicitado'
    ).select_related('usuario_destino').first()
    if not relevo:
        return
    mensaje = (
        f'*Guardia disponible*\n'
        f'El turno *{turno.nombre}* quedó sin cobertura.\n'
        f'Fecha: {formato_fecha(turno.fecha_inicio)}\n'
        f'Podés aceptar o rechazar el turno desde la app.'
    )
    mensaje_email = (
            f'Turno perdido: {turno.nombre}\n\n'
            f'El turno {turno.nombre} '
            f'Hora de inicio: {formato_fecha(turno.fecha_inicio)}'
        )
    enviar_email(relevo.usuario_destino, 'turno perdido', mensaje_email)
    enviar_msj_usuario(relevo.usuario_destino, mensaje)

