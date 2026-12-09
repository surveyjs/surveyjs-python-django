from django.apps import AppConfig
from django.db.backends.signals import connection_created
from django.db.models.signals import post_migrate


class ExamplesConfig(AppConfig):
    name = 'examples'

    def ready(self):
        # After `migrate`: the idempotent seed (examples/seed.py). Nothing here touches the database or the data
        # folder: `manage.py serve` checks its port first.
        from examples.db import unicode_lower
        from examples.seed import seed_after_migrate

        post_migrate.connect(seed_after_migrate, sender=self, dispatch_uid='examples.seed')
        # Each new database connection gets a Unicode lower() (examples/db.py), for records-query's text filters
        connection_created.connect(unicode_lower, dispatch_uid='examples.unicode_lower')
