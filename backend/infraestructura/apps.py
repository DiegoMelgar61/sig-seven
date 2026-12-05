from django.apps import AppConfig


class InfraestructuraConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'infraestructura'
    verbose_name = 'Infraestructura universitaria'

    def ready(self):
        from . import labels
        labels.apply()
