from django.utils import timezone

def formato_fecha(valor):
    return  timezone.localtime(valor).strftime('%d/%m/%Y %H:%M')