"""
The myth command::

    myth hello.myth                      compile it, and show the steps
    myth hello.myth --run                compile and run it, and only show what it shows
    myth hello.myth --compile --run      both
"""
import argparse
import sys
from pathlib import Path

from . import __version__
from .compiler import compile_source, format_source
from .errors import path_of
from .host import Computer
from .project import Folder
from .run import CannotRun, Run


def main(arguments=None):
    """Return 0 when all went well, for the shell."""
    parser = argparse.ArgumentParser(prog='myth', description='Compile and run Mythos programs.')
    parser.add_argument('file', type=Path, help='the .myth file with the OLYMPUS')
    parser.add_argument('--compile', action='store_true',
        help='compile it and show the steps, which is also what happens without any option')
    parser.add_argument('--run', action='store_true', help='compile and run it')
    parser.add_argument('--format', action='store_true', help='tidy the spacing of the file first')
    parser.add_argument('--wat', action='store_true', help='print the WebAssembly it compiles to')
    parser.add_argument('--version', action='version', version=f'Mythos {__version__}')
    options = parser.parse_args(arguments)
    for stream in (sys.stdout, sys.stderr):
        # Windows has other letters when the output goes to a file
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')

    path = options.file
    try:
        source = path.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeDecodeError) as error:
        return say(f"Can't read {path}: {error}")

    if options.format:
        formatted, _ = format_source(source)
        if formatted not in (None, source):
            path.write_text(formatted, encoding='utf-8', newline='\n')
            source = formatted
            say(f'{path}: formatted')

    result = compile_source(source, path.stem, Folder(path.parent, without=path))

    def place(file):
        return path if file in (None, path.stem) else path.parent / path_of(file)

    for problem in result.errors + result.warnings:
        say(f'{place(problem.file)}:{problem!r}')
    if result.errors:
        return say(f'{len(result.errors)} error{"" if len(result.errors) == 1 else "s"}, so it can\'t run')
    if options.wat:
        print(result.wat)
    if options.compile or not (options.run or options.wat):
        for step in result.steps:
            print(f'{step.name:<16}{step.detail}')
    if not options.run:
        return 0

    try:
        for event in (run := Run(result.wasm, Computer())).events():
            if event['type'] == 'echo':
                print(event['text'], flush=True)
            elif event['type'] == 'offer':
                run.answer(input('> ' if sys.stdin.isatty() else ''))
            elif event['type'] == 'failed':
                line = f':{event["line"]}:{event["char_line"]}' if event['line'] else ''
                return say(f'{place(result.files[event["file"]])}{line} {event["message"]}')
    except CannotRun as error:
        return say(error)
    except EOFError:
        return say('The program wants an answer, but there is nothing left to read')
    except KeyboardInterrupt:
        say('Stopped')
        return 130
    return 0


def say(message):
    print(message, file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
