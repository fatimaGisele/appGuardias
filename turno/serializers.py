from rest_framework import serializers
from .models import Turno
from usuario.models import Usuario
from relevo.models import Relevo
from usuario.serializers import UserSerializer
from calendario.services import guardar_evento_turno
from turno.scheduler import programar_notificaciones_turno
from vacacion.models import Vacacion
from datetime import timedelta
from django.utils import timezone

TOLERANCIA_INICIO = timedelta(minutes=5)

def validar_horario(inicio, fin, usuario, excluir_pk=None, turno_nuevo=False):
    if fin <= inicio:
        raise serializers.ValidationError(
            {'fecha_fin': 'La fecha de fin debe ser posterior a la de inicio.'}
            )
    if turno_nuevo and inicio < timezone.now() - TOLERANCIA_INICIO:
        raise serializers.ValidationError(    
            {'fecha_inicio': 'La fecha de inicio ya paso'}
        )
    if usuario:
        solapados = Turno.objects.filter(
            usuario_asignado = usuario,
            estado__in = ['programado', 'activo'],
            fecha_inicio__lt = fin,
            fecha_fin__gt = inicio,
        )
        if excluir_pk:
            solapados = solapados.exclude(pk = excluir_pk)
        otro = solapados.first()
        if otro:
            raise serializers.ValidationError(
                {
                    'usuario_asignado': f'{usuario.nombre} {usuario.apellido} ya tiene el turno '
                    f'"{otro.nombre}" en ese horario.'
                }
            )
    
class TurnoSerializer(serializers.ModelSerializer):
    # Mostra los datos del usuario asignado
    usuario_asignado = UserSerializer(read_only=True)
    
    class Meta:
        model = Turno
        fields = '__all__'
        read_only_fields = ['google_event_id']

    def validate(self, attrs):
        if self.instance is not None and ('fecha_inicio' in attrs or 'fecha_fin' in attrs):
            validar_horario(
                attrs.get('fecha_inicio', self.instance.fecha_inicio),
                attrs.get('fecha_fin', self.instance.fecha_fin),
                self.instance.usuario_asignado,
                excluir_pk=self.instance.pk,
            )
            return attrs

class TurnoCreateSerializer(serializers.ModelSerializer):
    usuario_relevo_id = serializers.PrimaryKeyRelatedField(
        queryset=Usuario.objects.filter(
            rol__nombre__in=['guardia','relevo'],  
            activo=True
        ),
        write_only=True
    )
    forzar = serializers.BooleanField(default=False, write_only=True)
    class Meta:
        model = Turno
        fields = [
            'nombre',
            'descripcion',
            'fecha_inicio',
            'fecha_fin',
            'calendario',
            'grupo_escalamiento',
            'usuario_asignado',   
            'usuario_relevo_id',
            'forzar'
            ]
        extra_kwargs = {
            'fecha_fin': {'required': True},
            'usuario_asignado': {'required':True, 'allow_null': False},
        }   
         
    def validate(self, data):
        forzar = data.pop('forzar', False)
        if data['usuario_asignado'] == data['usuario_relevo_id']:
            raise serializers.ValidationError(
            'El usuario encargado de la guardia y el relevo no pueden ser el mismo usuario.'
        )
        rol_nombre = data['usuario_asignado'].rol.nombre
        if rol_nombre not in ['guardia', 'relevo']:
            raise serializers.ValidationError(
            'El usuario asignado debe tener el rol de guardia o relevo'
        )
        validar_horario(data['fecha_inicio'], data['fecha_fin'], data['usuario_asignado'], turno_nuevo=True)
        if not forzar:
            inicio = data['fecha_inicio'].date()
            fin = data['fecha_fin'].date()

            vacas = Vacacion.objects.filter(
                usuario=data['usuario_asignado'],
                estado='aprobada',
                fecha_inicio__lte=fin,
                fecha_fin__gte=inicio,
            ).first()

            if vacas:
                raise serializers.ValidationError({
                    'usuario_asignado':(
                        f'{data["usuario_asignado"].nombre} {data["usuario_asignado"].apellido}'
                        f'Tiene vacaciones aprobadas del {vacas.fecha_inicio.strftime("%d/%m/%Y")}'
                        f'al {vacas.fecha_fin.strftime("%d/%m/%Y")}'
                        f'¿Queres asignarle la guardia de todos modos?'
                    )
                })
        data['forzar'] = forzar
        return data



        
    def create(self, validated_data):
        validated_data.pop('forzar', None)
        usuario_relevo = validated_data.pop('usuario_relevo_id')
        request = self.context.get('request')

        turno = Turno.objects.create(
            **validated_data,
            usuario_creador = request.user
        )

        Relevo.objects.create(
            turno_origen = turno,
            turno_destino = turno,
            usuario_origen_solicitante = request.user,
            usuario_destino = usuario_relevo,
            motivo = 'relevo solicitado',
            estado = 'solicitado'
        )
        guardar_evento_turno(turno)
        programar_notificaciones_turno(turno)
        return turno

            

class TurnoListSerializer(serializers.ModelSerializer):
    usuario_nombre = serializers.CharField(source='usuario_asignado.nombre', read_only=True)
    usuario_email = serializers.CharField(source='usuario_asignado.email', read_only=True)
    
    class Meta:
        model = Turno
        fields = [
            'idturno',
            'grupo_escalamiento',
            'usuario_asignado',
            'usuario_creador',
            'calendario',
            'nombre',
            'descripcion',
            'estado',
            'fecha_inicio',
            'fecha_fin',
            'fecha_creacion',
            'fecha_actualizacion',
            'usuario_nombre',
            'usuario_email'
            ]

