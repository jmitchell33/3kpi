"""Load 3kdb's map into the rooms: python manage.py load_map path/to/3k_shared.map

Safe to run again whenever the map has grown: rooms are updated by vnum, and exits are replaced
with the map's.
"""
from django.core.management.base import BaseCommand

from data import map_import


class Command(BaseCommand):
    help = "Load rooms and exits from 3kdb's TinTin map file"

    def add_arguments(self, parser):
        parser.add_argument('path')

    def handle(self, *args, **options):
        with open(options['path'], encoding='utf-8', errors='replace') as f:
            map_import.load(f, log=self.stdout.write)
