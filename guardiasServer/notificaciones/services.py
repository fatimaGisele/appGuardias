from twilio.rest import Client
from historial_notificacion.models import Historial_notificacion
import logging
from django.core.mail import send_mail
from django.conf import settings

logger = logging.getLogger(__name__)

TIPO_PUSH = 'push'
TIPO_WHATSAPP = 'whatsapp'
TIPO_EMAIL = 'email'

def _registrar(usuario, tipo, contenido, estado, error=None, escalamiento=None, relevo=None):
      
    Historial_notificacion.objects.create(
        usuario = usuario,
        escalamiento = escalamiento,
        relevo = relevo,
        tipo_notificacion = tipo,
        estado = estado,
        contenido = contenido,
        mensaje_error = error,
    )

    return estado == 'enviado'

def numero_whatsapp(telefono): #whatsapp twilio...da formato internaciona al num celular
    digitos = ''.join(c for c in str(telefono or '') if c.isdigit()).lstrip('0')
    if len(digitos) == 12 and digitos[2:4] == '15':   #se saca el 15
        digitos = digitos[:2] + digitos[4:]
    if len(digitos) == 10:      #cod area + num sin codigo de pais
        return '549' + digitos
    if digitos.startswith('54') and not digitos.startswith('549') and len(digitos) == 12:
        return '549' + digitos[2:]     # tiene el 54 pero le falta el 9
    return digitos

def enviar_whatsapp(usuario, mensaje, escalamiento=None, relevo=None):
    #se envia whatsapp via twilio
    try:
        cliente = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        cliente.messages.create(
            from_=settings.TWILIO_WHATSAPP_FROM,
            to= f"whatsapp:+{numero_whatsapp(usuario.telefono)}",
            body=mensaje
        )
    except Exception as e:
        logger.error(f"el mensaje fallo al ser enviando al whatsapp del usuario {usuario.email}: {e}")
        return _registrar(usuario, TIPO_WHATSAPP, mensaje, 'fallido', str(e), escalamiento, relevo)
    return _registrar(usuario, TIPO_WHATSAPP, mensaje, 'enviado', None, escalamiento, relevo) 


def enviar_msj_usuario(usuario, mensaje, escalamiento=None, relevo=None):
    return enviar_whatsapp(usuario, mensaje, escalamiento, relevo)


def enviar_email(usuario, asunto ,mensaje, escalamiento=None, relevo=None):

    contenido = f'{asunto}\n\n{mensaje}'
    if not usuario.email:
        return _registrar(usuario, TIPO_EMAIL, contenido, 'fallido', 'El usuario no tiene email', escalamiento, relevo)
    try:
        send_mail(
            subject= asunto,
            message= mensaje,
            from_email= settings.DEFAULT_FROM_EMAIL,
            recipient_list= [usuario.email],
            fail_silently= False,
        )
       
    except Exception as e:
        logger.error(f'error al enviar mail {e}')
        return _registrar(usuario, TIPO_EMAIL, contenido, 'fallido', str(e), escalamiento, relevo)
    return _registrar(usuario, TIPO_EMAIL, contenido, 'enviado', None, escalamiento, relevo)

def _firebase_app():
    ruta = settings.FIREBASE_CREDENTIALS_FILE
    if not ruta:
        return None
    try:
        import firebase_admin
        from firebase_admin import credentials
    except ImportError:
        logger.error('Falta instalar firebase-admin (pip install firebase-admin)')
        return None
    try:
        return firebase_admin.get_app()
    except ValueError:
        pass
    try:
        return firebase_admin.initialize_app(credentials.Certificate(str(ruta)))
    except Exception as e:
        logger.error(f'no se pudo iniciar Firebase: {e}')
        return None


def enviar_push(usuario, titulo, cuerpo, escalamiento=None, relevo=None, datos=None):
    contenido = f'{titulo}\n\n{cuerpo}'
    if not usuario.fcm_token:
        return _registrar(usuario, TIPO_PUSH, contenido, 'fallido', 'El usuario no tiene token de la app', escalamiento, relevo)
    if _firebase_app() is None:
        return _registrar(usuario, TIPO_PUSH, contenido, 'fallido', 'Firebase no esta configurado', escalamiento, relevo)

    from firebase_admin import messaging
    mensaje = messaging.Message(
        notification = messaging.Notification(title=titulo, body=cuerpo),
        data = {k: str(v) for k, v in (datos or {}).items()},  # FCM solo acepta texto
        token = usuario.fcm_token,
        android = messaging.AndroidConfig(priority='high'),
    )
    try:
        messaging.send(mensaje)
    except (messaging.UnregisteredError, messaging.SenderIdMismatchError) as e:
        # el token ya no sirve.... se va a borra
        usuario.fcm_token = None
        usuario.save(update_fields=['fcm_token'])
        return _registrar(usuario, TIPO_PUSH, contenido, 'fallido', f'Token invalido, se elimino: {e}', escalamiento, relevo)
    except Exception as e:
        logger.error(f'error enviando push al usuario {usuario.email}: {e}')
        return _registrar(usuario, TIPO_PUSH, contenido, 'fallido', str(e), escalamiento, relevo)
    return _registrar(usuario, TIPO_PUSH, contenido, 'enviado', None, escalamiento, relevo)