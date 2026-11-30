import logging
import time

from django.core.management.base import BaseCommand
from django.db import DatabaseError, close_old_connections

from apps.library.models import Photo, Video
from apps.library.services.converter import claim_next, convert_video, queue_pending_conversions
from apps.library.services.photos import claim_next_photo, run_photo_job


class Command(BaseCommand):
    help = "Worker em segundo plano: conversão de vídeos e/ou processamento de fotos."

    def add_arguments(self, parser):
        parser.add_argument("--queue", choices=["videos", "photos", "all"], default="all",
                            help="Qual fila processar (padrão: todas)")
        parser.add_argument("--once", action="store_true", help="Processa a fila uma vez e sai")
        parser.add_argument("--interval", type=int, default=5, help="Segundos entre verificações")

    def handle(self, *args, **options):
        logging.basicConfig(level=logging.INFO, format=f"[worker:{options['queue']}] %(message)s")
        queue = options["queue"]
        do_videos = queue in ("videos", "all")
        do_photos = queue in ("photos", "all")
        self.wait_for_database()

        if do_videos:
            # Conversões interrompidas (container reiniciado) voltam para a fila
            interrupted = Video.objects.filter(status=Video.STATUS_CONVERTING).update(status=Video.STATUS_PENDING)
            queued = queue_pending_conversions()
            self.backfill_dimensions()
            self.stdout.write(f"[worker] vídeos: {queued} enfileirado(s), {interrupted} retomado(s)")
        if do_photos:
            pending = Photo.objects.filter(status=Photo.STATUS_PENDING).count()
            self.stdout.write(f"[worker] fotos: {pending} na fila")

        while True:
            close_old_connections()
            worked = False
            try:
                # Fotos primeiro: são rápidas e não devem esperar conversões longas
                if do_photos:
                    photo = claim_next_photo()
                    if photo:
                        run_photo_job(photo)
                        continue
                if do_videos:
                    video = claim_next()
                    if video:
                        convert_video(video)
                        worked = True
            except DatabaseError as exc:
                self.stderr.write(f"[worker] erro no banco: {exc}")
                time.sleep(options["interval"])
                continue

            if worked:
                continue
            if options["once"]:
                return
            time.sleep(options["interval"])

    def backfill_dimensions(self):
        """Vídeos cadastrados antes de existir largura/altura (para detectar verticais)."""
        from apps.library.services.media import probe_dimensions
        for video in Video.objects.filter(width__isnull=True):
            width, height = probe_dimensions(video.file.path)
            if width:
                Video.objects.filter(pk=video.pk).update(width=width, height=height)

    def wait_for_database(self):
        """Aguarda as migrações terem sido aplicadas pelo container web."""
        while True:
            try:
                Video.objects.filter(status=Video.STATUS_PENDING).exists()
                Photo.objects.filter(status=Photo.STATUS_PENDING).exists()
                return
            except DatabaseError:
                self.stdout.write("[worker] aguardando banco/migrações...")
                close_old_connections()
                time.sleep(3)
