"""
Programs that run for the page. Each one gets a folder of its own, with the files
that it can use in there, and that folder is gone when the program ends.
"""
import json
import shutil
import tempfile
import uuid
from pathlib import Path
from threading import BoundedSemaphore
from time import monotonic, sleep

from django.conf import settings

from myth.host import HostError, LockedComputer
from myth.run import CannotRun, Run

FOLDER = Path(tempfile.gettempdir(), 'mythos-runs')
# An answer can arrive at another process of the server than the one that runs
# the program. So it is passed on with a file, next to the folder of the program
ANSWER = 'answer.json'

places = BoundedSemaphore(settings.MYTH_MAX_RUNS)


def stream(result, compiled, saved):
    """Run what the compiler made, and give a line of JSON for each thing that
    happens. ``saved`` has the files that the program can use, by name."""
    if result.errors:
        yield line(type='compiled', run=None, **compiled)
        return
    folder = FOLDER / str(uuid.uuid4())
    if not places.acquire(blocking=False):
        yield line(type='compiled', run=folder.name, **compiled)
        yield line(**failed('Too many programs are running right now. Try again in a moment'))
        return
    try:
        folder.mkdir(parents=True)
        yield line(type='compiled', run=folder.name, **compiled)
        yield from play(result, folder, saved)
    finally:
        # Also when nobody listens any more: then this stops at a yield
        shutil.rmtree(folder, ignore_errors=True)
        places.release()


def play(result, folder, saved):
    files = folder / 'files'
    files.mkdir()
    computer = LockedComputer(files)
    try:
        for name, text in saved.items():
            computer.call('std.files.write', [name, text])
        run = Run(result.wasm, computer, settings.MYTH_SECONDS)
    except (HostError, CannotRun) as error:
        yield line(**failed(str(error)))
        return

    events = run.events()
    try:
        for event in events:
            if event['type'] in ('done', 'failed'):
                event['saved'] = changes(files, saved)
            if event['type'] == 'failed':
                event['file'] = result.files[event['file']]
            yield line(**event)
            if event['type'] == 'offer':
                text = yield from wait_for_answer(folder / ANSWER)
                if text is None:
                    yield line(**failed('Stopped, because there was no answer', changes(files, saved)))
                    return
                run.answer(text)
    finally:
        events.close()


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
    draft = folder / 'draft.json'
    draft.write_text(json.dumps(text), encoding='utf-8')
    draft.replace(folder / ANSWER)
    return True


def changes(files, saved):
    """The files that a program made or changed, with None for the ones it
    removed."""
    now = {
        path.relative_to(files).as_posix(): path.read_text(encoding='utf-8')
        for path in files.rglob('*') if path.is_file()}
    return {
        **{name: text for name, text in now.items() if saved.get(name) != text},
        **{name: None for name in saved if name not in now}}


def failed(message, saved=None):
    return {'type': 'failed', 'message': message, 'file': None, 'line': 0, 'char_line': 0, 'saved': saved or {}}


def line(**message):
    return json.dumps(message, ensure_ascii=False) + '\n'
