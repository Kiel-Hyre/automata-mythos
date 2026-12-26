"""
Runs a compiled program. WebAssembly needs something to run it, which is Node.js
here. That is a process of its own which can only do sums and ask for the rest,
see runner/main.mjs. The rest is done by a Computer, see host.py.
"""
import base64
import json
import os
import shutil
import subprocess
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Thread
from time import monotonic

from .host import Computer, HostError

RUNNER = Path(__file__).with_name('runner')
MAX_LINES = 10_000  # with a limit


class CannotRun(Exception):
    """This computer can't run programs."""


class Run:
    """
    One program that is running::

        run = Run(result.wasm, Computer())
        for event in run.events():
            if event['type'] == 'offer':
                run.answer(input())

    An event is ``{'type': 'echo', 'text'}``, ``{'type': 'offer'}``, or the last
    one: ``{'type': 'done'}`` or ``{'type': 'failed', 'message', 'file', 'line',
    'char_line'}``. The file is a number, for ``Result.files``.

    With ``seconds`` it gets no more time than that, without the time that it
    waits for an answer. It is meant for programs of someone else, so then there
    is a limit to how much it can show too.
    """

    def __init__(self, wasm, computer=None, seconds=None):
        node = shutil.which('node')
        if not node:
            raise CannotRun('Running a program needs Node.js, from https://nodejs.org')
        self.computer = computer or Computer()
        self.seconds = seconds
        self.is_stopped = False
        self.messages = Queue(1000)
        options = ['--max-old-space-size=256']
        if seconds:
            # Node has no use for files either, so take that away as well. This
            # needs Node 22.13, and an older one refuses to start
            options += ['--permission', f'--allow-fs-read={RUNNER}']
        # Not the rest of the environment, that can have secrets in it
        kept = {name: os.environ[name] for name in ('PATH', 'SYSTEMROOT', 'TEMP', 'HOME') if name in os.environ}
        self.process = subprocess.Popen(
            [node, *options, str(RUNNER / 'main.mjs')], env=kept, text=True, encoding='utf-8',
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        Thread(target=self._listen, daemon=True).start()
        self._send(base64.b64encode(wasm).decode())

    def _listen(self):
        for line in self.process.stdout:
            self._put(json.loads(line))
        self._put(None)

    def _put(self, message):
        while not self.is_stopped:
            try:
                return self.messages.put(message, timeout=0.5)
            except Full:
                pass  # what shows the lines is slower than the program

    def _send(self, message):
        try:
            self.process.stdin.write(json.dumps(message) + '\n')
            self.process.stdin.flush()
        except (OSError, ValueError):
            pass  # it ended, and the next message tells why

    def events(self):
        left, lines = self.seconds, 0
        try:
            while True:
                started = monotonic()
                message = self._next(left)
                if message is None:
                    yield failed(self._last_words())
                    return
                if message == 'late':
                    yield failed(f'Stopped after {self.seconds} second{"" if self.seconds == 1 else "s"}. Does a loop never end?')
                    return
                if message['type'] == 'call':
                    self._send(self._call(message))
                if left is not None:
                    left -= monotonic() - started
                if message['type'] == 'echo':
                    lines += 1
                    if self.seconds and lines > MAX_LINES:
                        yield failed(f'Stopped after {MAX_LINES} lines. Does a loop never end?')
                        return
                if message['type'] != 'call':
                    yield message
                if message['type'] in ('done', 'failed'):
                    return
        finally:
            self.stop()

    def _next(self, left):
        end = None if left is None else monotonic() + left
        while True:
            wait = 0.2 if end is None else min(0.2, end - monotonic())
            if wait <= 0:
                return 'late'
            try:
                # Never long at once, because Ctrl+C has to wait for it on Windows
                return self.messages.get(timeout=wait)
            except Empty:
                pass

    def _call(self, message):
        try:
            return {'value': self.computer.call(message['name'], message['values'])}
        except HostError as error:
            return {'error': str(error)}

    def _last_words(self):
        """Why Node ended without telling how it went."""
        words = self.process.stderr.read()
        if 'bad option' in words:
            return 'This needs Node.js 22.13 or newer'
        return 'The program ran out of memory' if 'memory' in words else 'The program ended unexpectedly'

    def answer(self, text):
        """What someone typed for an OFFER."""
        self._send({'value': text})

    def stop(self):
        self.is_stopped = True
        self.process.kill()
        self.process.wait()
        for stream in (self.process.stdin, self.process.stderr):
            try:
                stream.close()
            except OSError:
                pass


def failed(message):
    return {'type': 'failed', 'message': message, 'file': 0, 'line': 0, 'char_line': 0}
