from apscheduler.schedulers.background import BackgroundScheduler
from django_apscheduler.jobstores import DjangoJobStore
from apscheduler.jobstores.base import JobLookupError
from django.utils import timezone
from turno.models import Turno
from turno.services import notificar_turno_perdido
from guardiasServer.notificaciones.services import enviar_msj_usuario, enviar_push
from datetime import timedelta
import logging
from guardiasServer.fechas import formato_fecha
from escalamiento.services import procesar_escalamientos

logger = logging.getLogger(__name__)
PLAZO_TURNO_PERDIDO = timedelta(minutes=30)

def verificar_turnos_perdidos():
    limite = timezone.now() - PLAZO_TURNO_PERDIDO

    turnos_perdidos = Turno.objects.filter(
        estado = 'programado',
        fecha_inicio__lte = limite,
    )
    for turno in turnos_perdidos:
        try:
            turno.estado = 'perdido'
            turno.save()
            notificar_turno_perdido(turno)
        except Exception as e:
            logger.exception(e)

def completar_turnos_finalizados():
    # el turno activo con check-in, o tomado por un relevo pasa a completado cuando llega su fecha de fin.
    for turno in Turno.objects.filter(estado='activo', fecha_fin__lte=timezone.now()):
        try:
            turno.estado = 'completado'
            turno.save(update_fields=['estado', 'fecha_actualizacion'])
        except Exception as e:
            logger.exception(e)

def notificar_inicio_turno(turno_id):
    try:
        turno = Turno.objects.get(idturno=turno_id, estado='programado')
        if not turno.usuario_asignado:
            return
        mensaje = (
            f'*Tu turno está por comenzar*\n'
            f'Turno: {turno.nombre}\n'
            f'Hora de inicio: {formato_fecha(turno.fecha_inicio)}\n'
            f'Por favor presentate a tiempo.'
        )
        enviar_push(
            turno.usuario_asignado, 'Tu turno está por comenzar',
            f'{turno.nombre}: empieza a las {formato_fecha(turno.fecha_inicio)}. Hacé el check-in desde la app.',
            datos={'tipo': 'inicio_turno', 'turno_id': turno.idturno},
        )
        enviar_msj_usuario(turno.usuario_asignado, mensaje)
    except Turno.DoesNotExist:
        pass 


def notificar_recordatorio_turno(turno_id):
    try:
        turno = Turno.objects.get(idturno=turno_id, estado='programado')
        if not turno.usuario_asignado:
            return
        mensaje = (
            f'*Tu turno comienza en 30 minutos*\n'
            f'Turno: {turno.nombre}\n'
            f'Hora de inicio: {formato_fecha(turno.fecha_inicio)}'
        )
        enviar_push(
            turno.usuario_asignado, 'Tu turno comienza en 30 minutos',
            f'El turno: {turno.nombre} empieza a las: {formato_fecha(turno.fecha_inicio)}',
            datos={'tipo': 'recordatorio_turno', 'turno_id': turno.idturno},
        )
        enviar_msj_usuario(turno.usuario_asignado, mensaje=mensaje)
    except Turno.DoesNotExist:
        pass

scheduler = None

def iniciar_scheduler():
    global scheduler
    scheduler = BackgroundScheduler()
    scheduler.add_jobstore(DjangoJobStore(), 'default')

    scheduler.add_job(
        verificar_turnos_perdidos,
        trigger='interval',
        minutes=5,          
        id='verificar_turnos_perdidos',
        replace_existing=True
    )
    scheduler.add_job(
        completar_turnos_finalizados,
        trigger='interval',
        minutes=5,
        id='completar_turnos_finalizados',
        replace_existing=True
    )
    scheduler.add_job(
        procesar_escalamientos,
        trigger='interval',
        minutes = 1,
        id= 'procesar_escalamientos',
        replace_existing= True
    )
    scheduler.start()

def cancelar_notificaciones_turno(turno_id):
    # va a quita los avisos programados de un turno cuando se lo editar o borra
    if scheduler is None or not scheduler.running:
        return
    for job_id in (f'RECORDATORIO DE TURNO{turno_id}', f'inicio de turno{turno_id}'):
        try:
            scheduler.remove_job(job_id)
        except JobLookupError:
            pass

def programar_notificaciones_turno(turno):
    if scheduler is None or not scheduler.running: #Se llama al crear un turno para programar las notificaciones
        return
    
    #notificar media hora antes del inico del turnillo
    media_hora_antes = turno.fecha_inicio - timedelta(minutes=30)
    if media_hora_antes > timezone.now():
        scheduler.add_job(
            notificar_recordatorio_turno,
            trigger = 'date',
            run_date = media_hora_antes,
            args = [turno.idturno],
            id = f'RECORDATORIO DE TURNO{turno.idturno}',
            replace_existing = True
        )

    #notificar al momento de inicio del turo
    if turno.fecha_inicio > timezone.now():
        scheduler.add_job(
           notificar_inicio_turno,
           trigger = 'date',
           run_date = turno.fecha_inicio,
           args = [turno.idturno],
           id= f'inicio de turno{turno.idturno}',
           replace_existing = True
        )
        