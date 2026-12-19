from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ('usuario', '0004_usuario_fcm_token'),
    ]

    operations = [
        migrations.AddField(
            model_name='usuario',
            name='debe_cambiar_password',
            field=models.BooleanField(default=False),
        ),
    ]