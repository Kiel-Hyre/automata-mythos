from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from backend.apps.lexxer.generate.myth.compiler import compile_source, format_source


class Command(BaseCommand):
    help = 'Check a Mythos program. Programs only run in the browser.'

    def add_arguments(self, parser):
        parser.add_argument('file', type=Path, help='the .myth file to check')
        parser.add_argument('--format', action='store_true',
            help='tidy the spacing of the file first')
        parser.add_argument('--wat', action='store_true',
            help='print the WebAssembly it compiles to')

    def handle(self, *args, **options):
        path = options['file']
        try:
            source = path.read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError) as error:
            raise CommandError(f"Can't read {path}: {error}")

        if options['format']:
            formatted, _ = format_source(source)
            if formatted not in (None, source):
                path.write_text(formatted, encoding='utf-8')
                source = formatted
                self.stderr.write(f'{path}: formatted')

        # What it SUMMONs is looked for in the same folder
        files = {
            other.stem: other.read_text(encoding='utf-8', errors='replace')
            for other in path.parent.glob('*.myth') if other != path}
        result = compile_source(source, path.stem, files)
        for problem in result.errors + result.warnings:
            place = path.with_stem(problem.file) if problem.file else path
            self.stderr.write(f'{place}:{problem!r}')
        if result.errors:
            raise CommandError(f'{len(result.errors)} error(s)')
        if options['wat']:
            self.stdout.write(result.wat)
        else:
            for step in result.steps:
                self.stdout.write(f'{step.name:<16}{step.detail}')
