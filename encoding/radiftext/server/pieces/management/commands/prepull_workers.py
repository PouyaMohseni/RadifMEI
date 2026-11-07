"""python manage.py prepull_workers: fetch the detection workers' images onto the nodes (pieces/jobs.py prepull)."""
from django.core.management.base import BaseCommand

from pieces import jobs


class Command(BaseCommand):
    help = "Fetch the worker images onto the nodes ahead of time."

    def handle(self, *args, **opts):
        if not jobs.available():
            self.stdout.write("No cluster here: nothing to fetch.")
            return
        for name in jobs.prepull():
            self.stdout.write(name)
