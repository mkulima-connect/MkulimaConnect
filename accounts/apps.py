from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'

    def ready(self):
        from .bootstrap import bootstrap_superuser

        post_migrate.connect(
            bootstrap_superuser,
            sender=self,
            dispatch_uid="accounts.bootstrap_superuser",
        )
