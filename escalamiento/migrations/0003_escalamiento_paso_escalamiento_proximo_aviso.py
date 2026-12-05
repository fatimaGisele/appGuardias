from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('escalamiento', '0002_rename_incidencia_id_escalamiento_incidencia'),
    ]

    operations = [
        migrations.AddField(
            model_name='escalamiento',
            name='paso',
            field=models.IntegerField(default=0),
        ),
        migrations.AddField(
            model_name='escalamiento',
            name='proximo_aviso',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]