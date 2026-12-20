from django.core.management.base import BaseCommand

from apps.dfia_parser import tasks
from apps.dfia_parser.models import ParserDocument, Status
from apps.dfia_parser.services import discovery, pipeline


class Command(BaseCommand):
    help = "Discover DFIA PDFs under settings.DFIA_PARSER_DIRS. --process queues them to Celery; --sync parses inline."

    def add_arguments(self, p):
        p.add_argument("--process", action="store_true")
        p.add_argument("--sync", action="store_true")

    def handle(self, *a, **o):
        self.stdout.write(str(discovery.scan()))
        ids = list(ParserDocument.objects.filter(status=Status.DISCOVERED).values_list("id", flat=True))
        if o["sync"]:
            for i in ids:
                self.stdout.write(f"{i}: {pipeline.process(i)}")
        elif o["process"]:
            tasks.enqueue(ids)
            self.stdout.write(f"queued {len(ids)}")
