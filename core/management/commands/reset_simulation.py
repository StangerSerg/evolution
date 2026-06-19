from django.core.management.base import BaseCommand
from django.db import connection

from core.models import Phytoplankton, Zooplankton, DeadOrganism, EventLog, Cell, RunConfig, RunSummary


class Command(BaseCommand):
    help = 'Полный сброс симуляции (очистка всех данных и автоинкрементов)'

    def handle(self, *args, **options):
        self.stdout.write('Очистка БД...')

        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM core_zooplankton")
            cursor.execute("DELETE FROM core_phytoplankton")
            cursor.execute("DELETE FROM core_deadorganism")
            cursor.execute("DELETE FROM core_cell")
            cursor.execute("DELETE FROM core_eventlog")
            cursor.execute("DELETE FROM core_runconfig")
            cursor.execute("DELETE FROM core_runsummary")

        # Сброс автоинкрементов (SQLite/PostgreSQL)
        tables = [
            'core_zooplankton',
            'core_phytoplankton',
            'core_deadorganism',
            'core_eventlog',
            'core_cell',
            'core_runconfig',
            'core_runsunmmary',
        ]

        db_engine = connection.vendor
        with connection.cursor() as cursor:
            for table in tables:
                try:
                    if db_engine == 'sqlite':
                        cursor.execute(f"DELETE FROM sqlite_sequence WHERE name='{table}'")
                    elif db_engine == 'postgresql':
                        cursor.execute(f"ALTER SEQUENCE {table}_id_seq RESTART WITH 1")
                except Exception:
                    pass

        self.stdout.write(self.style.SUCCESS('База очищена. Можно запускать симуляцию заново!'))