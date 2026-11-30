from django.core.management.base import BaseCommand

from apps.library.services.scanner import scan_library


class Command(BaseCommand):
    help = "Importa vídeos de MEDIA_ROOT/library espelhando a estrutura de pastas."

    def add_arguments(self, parser):
        parser.add_argument("--no-covers", action="store_true", help="Não gerar capas automaticamente")

    def handle(self, *args, **options):
        stats = scan_library(generate_covers=not options["no_covers"])
        self.stdout.write(self.style.SUCCESS(
            f"Pastas novas: {stats['folders']} | Vídeos novos: {stats['videos']} | Fotos novas: {stats['photos']} | "
            f"Na fila de conversão: {stats['queued']} | Removidos: {stats['removed']}"
        ))
