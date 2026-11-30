import logging
import time

from django.core.management.base import BaseCommand
from django.db import DatabaseError, close_old_connections

from apps.library.models import Video
from apps.library.services.converter import claim_next, convert_video, queue_pending_conversions


class Command(BaseCommand):
    help = "Worker que converte vídeos da fila (MKV/AVI -> MP4)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Processa a fila uma vez e sai")
        parser.add_argument("--interval", type=int, default=5, help="Segundos entre verificações")

    def handle(self, *args, **options):
        logging.basicConfig(level=logging.INFO, format="[worker] %(message)s")
        self.wait_for_database()

        # Conversões interrompidas (container reiniciado) voltam para a fila
        interrupted = Video.objects.filter(status=Video.STATUS_CONVERTING).update(status=Video.STATUS_PENDING)
        queued = queue_pending_conversions()
        self.stdout.write(f"[worker] iniciado — {queued} enfileirado(s), {interrupted} retomado(s)")

        while True:
            close_old_connections()
            try:
                video = claim_next()
            except DatabaseError as exc:
                self.stderr.write(f"[worker] erro no banco: {exc}")
                time.sleep(options["interval"])
                continue

            if video:
                convert_video(video)
                continue
            if options["once"]:
                return
            time.sleep(options["interval"])

    def wait_for_database(self):
        """Aguarda as migrações terem sido aplicadas pelo container web."""
        while True:
            try:
                Video.objects.filter(status=Video.STATUS_PENDING).exists()  # exige colunas novas
                return
            except DatabaseError:
                self.stdout.write("[worker] aguardando banco/migrações...")
                close_old_connections()
                time.sleep(3)
