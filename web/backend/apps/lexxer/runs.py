"""
Passes what the page asks on to Mythos, in the folder myth. That is a process of
its own in Node.js for each request, see myth/locked.mjs. It can't reach anything,
and here is the time limit.
"""
import json
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from threading import BoundedSemaphore, Timer
from time import monotonic, sleep

from django.conf import settings

MYTH = Path(settings.BASE_DIR).parent / 'myth'
FOLDER = Path(tempfile.gettempdir(), 'mythos-runs')
# An answer can arrive at another process of the server than the one that runs
# the program. So it is passed on with a file, in a folder with the name of the run
ANSWER = 'answer.json'

places = BoundedSemaphore(settings.MYTH_MAX_RUNS)


class NoAnswer(Exception):
    """Mythos can't work, or took too long."""


class Myth:
    """One request, and what comes back."""

    def __init__(self, **request):
        node = shutil.which('node')
        if not node:
            raise NoAnswer('This server needs Node.js 22.13 or newer')
        # Not the settings of the server, because those can have secrets in them
        kept = {name: os.environ[name] for name in ('PATH', 'SYSTEMROOT') if name in os.environ}
        self.left = settings.MYTH_SECONDS
        self.is_late = False
        self.process = subprocess.Popen(
            [node, '--permission', f'--allow-fs-read={MYTH}', '--max-old-space-size=256', str(MYTH / 'locked.mjs')],
            env=kept, text=True, encoding='utf-8',
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.send(request)

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.process.kill()
        self.process.wait()
        for stream in (self.process.stdin, self.process.stdout):
            try:
                stream.close()
            except OSError:
                pass

    def send(self, message):
        try:
            self.process.stdin.write(json.dumps(message) + '\n')
            self.process.stdin.flush()
        except OSError:
            pass  # it ended, and receive tells so

    def receive(self):
        """The next line. The time that this takes is taken from what is left."""
        started = monotonic()
        timer = Timer(max(self.left, 0), self.stop_late)
        timer.start()
        try:
            line = self.process.stdout.readline()
        finally:
            timer.cancel()
        self.left -= monotonic() - started
        if line.endswith('\n'):
            return line
        if self.is_late:
            seconds = settings.MYTH_SECONDS
            raise NoAnswer(f'Stopped after {seconds} second{"" if seconds == 1 else "s"}. Does a loop never end?')
        raise NoAnswer('The program ended unexpectedly')

    def stop_late(self):
        self.is_late = True
        self.process.kill()


def ask(**request):
    """The answer to one that needs no more than that, in JSON."""
    with Myth(**request) as myth:
        return myth.receive()


def stream(**request):
    """Compile and run a program, and give a line of JSON for each thing that
    happens. The first one has what the compiler made of it, and the name of the
    run, for ``answer``."""
    name = str(uuid.uuid4())
    if not places.acquire(blocking=False):
        yield failed('Too many programs are running right now. Try again in a moment')
        return
    folder = FOLDER / name
    try:
        folder.mkdir(parents=True)
        with Myth(action='run', **request) as myth:
            compiled = json.loads(myth.receive())
            can_run = compiled['success']
            yield line(type='compiled', run=name if can_run else None, **compiled)
            while can_run:
                event = myth.receive()
                yield event
                kind = json.loads(event)['type']
                if kind in ('done', 'failed'):
                    return
                if kind == 'offer':
                    text = yield from wait_for_answer(folder / ANSWER)
                    if text is None:
                        yield failed('Stopped, because there was no answer')
                        return
                    myth.send(text)
    except NoAnswer as error:
        yield failed(str(error))
    finally:
        # Also when nobody listens any more: then this stops at a yield
        shutil.rmtree(folder, ignore_errors=True)
        places.release()


def wait_for_answer(path):
    end = monotonic() + settings.MYTH_PATIENCE
    while monotonic() < end:
        # An empty line now and then, to find out whether the page is still there
        yield '\n'
        for _ in range(40):
            try:
                text = json.loads(path.read_text(encoding='utf-8'))
                path.unlink()
                return text
            except (FileNotFoundError, PermissionError):
                sleep(0.025)
    return None


def answer(run, text):
    """Give a program what someone typed. Returns whether it is still there."""
    folder = FOLDER / run
    if not folder.is_dir():
        return False
    # First next to it, so that nobody can read half of it
    draft = folder / f'{uuid.uuid4()}.json'
    try:
        draft.write_text(json.dumps(text), encoding='utf-8')
        draft.replace(folder / ANSWER)
    except OSError:
        return False  # the program just ended
    return True


def failed(message):
    return line(type='failed', message=message, file=None, line=0, char_line=0, saved={})


def line(**message):
    return json.dumps(message, ensure_ascii=False) + '\n'
