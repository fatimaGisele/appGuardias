from django.core.management.base import BaseCommand, CommandError
from guardiasServer.notificaciones.services import enviar_push, enviar_whatsapp, enviar_email
from historial_notificacion.models import Historial_notificacion
from usuario.models import Usuario

class Command(BaseCommand):
    help = (
        'Manda una notificacion de prueba al usuario para comprobar que los mensajes lleguen bien.\n'
        'Ejemplo: python manage.py probar_notificaciones correo@usuario.com --canal push'
    )

    def add_arguments(self, parser):
        parser.add_argument('email', help='Email del usuario que recibe la prueba')
        parser.add_argument('--canal', choices=['push', 'whatsapp', 'email', 'todos'], default='todos')

    def handle(self, *args, **opciones):
        try:
            usuario = Usuario.objects.get(email=opciones['email'])
        except Usuario.DoesNotExist:
            raise CommandError(f"No existe un usuario con el email {opciones['email']}")
        texto = 'Mensaje de prueba. Si lo ves....los milagros existen xD.'
        pruebas = {
            'push': lambda: enviar_push(usuario, 'Prueba de Blindspot', texto),
            'whatsapp': lambda: enviar_whatsapp(usuario, texto),
            'email': lambda: enviar_email(usuario, 'Prueba de Blindspot', texto),
        }
        canales = list(pruebas) if opciones['canal'] == 'todos' else [opciones['canal']]
        for c in canales:
            ok = pruebas[c]()
            ultimo = Historial_notificacion.objects.filter(usuario = usuario).order_by('-pk').first()
            if ok:
                self.stdout.write(self.style.SUCCESS(f'{c}: ANDAAAAAAAAA :x '))
            else:
                self.stdout.write(self.style.ERROR(f'{c}: nOoooooo -> {ultimo.mensaje_error}'))
                
