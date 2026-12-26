from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from backend.apps.lexxer.generate.myth.compiler import compile_source


class Command(BaseCommand):
    help = 'Check a Mythos program for errors. Programs only run in the browser.'

    def add_arguments(self, parser):
        parser.add_argument('file', type=Path, help='the .myth file to check')
        parser.add_argument('--wat', action='store_true',
            help='print the WebAssembly it compiles to')

    def handle(self, *args, **options):
        path = options['file']
        try:
            source = path.read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError) as error:
            raise CommandError(f"Can't read {path}: {error}")

        result = compile_source(source)
        for error in result.errors:
            self.stderr.write(f'{path}:{error!r}')
        if result.errors:
            raise CommandError(f'{len(result.errors)} error(s)')
        self.stdout.write(result.wat if options['wat'] else f'{path}: no errors')
