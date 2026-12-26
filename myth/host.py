"""
What the libraries in library/std ask of the computer: files, the time and other
computers. The rest of those libraries is Mythos.

``Computer`` lets a program do what you can do yourself. ``LockedComputer`` is for
running a program of someone you don't know.
"""
import os
import re
import sys
import time
from datetime import datetime
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

SECONDS = 30  # how long to wait for an answer of another computer
MAX_ANSWER = 10_000_000  # bytes


class HostError(Exception):
    """Something that didn't work, in words for the one who runs the program."""


class Computer:

    def __init__(self, folder='.'):
        self.folder = Path(folder)

    def call(self, name, values):
        """Do ``std.files.read`` and give back its REWARD."""
        _, file, quest = name.split('.')
        return getattr(self, f'{file}_{quest}')(*values)

    # std.files

    def path(self, text):
        if not text:
            raise HostError('The name of the file is empty')
        return self.folder / text

    def files_read(self, text):
        with trouble(text, 'read'):
            # Also when another program put a mark for UTF-8 in front
            return self.path(text).read_text(encoding='utf-8-sig')

    def files_write(self, text, content, mode='w'):
        path = self.path(text)
        with trouble(text, 'written'):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open(mode, encoding='utf-8', newline='\n') as file:
                file.write(content)

    def files_append(self, text, content):
        self.files_write(text, content, 'a')

    def files_exists(self, text):
        with trouble(text, 'found'):
            return self.path(text).exists()

    def files_remove(self, text):
        path = self.path(text)
        with trouble(text, 'removed'):
            if path.is_dir():
                raise HostError(f'"{text}" is a folder, and only files can be removed')
            path.unlink()

    def files_list(self, text):
        with trouble(text, 'listed'):
            return sorted(
                item.name + ('/' if item.is_dir() else '') for item in self.path(text or '.').iterdir())

    # std.os

    def os_name(self):
        return {'win32': 'windows', 'darwin': 'macos'}.get(sys.platform, 'linux')

    def os_folder(self):
        return str(self.folder.resolve())

    def os_variable(self, name):
        return os.environ.get(name, '')

    # std.time

    def time_now(self):
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    def time_clock(self):
        return time.time_ns() // 1_000_000

    def time_sleep(self, milliseconds):
        # A GOLD comes as text, because JSON has no numbers of that size
        time.sleep(min(max(int(milliseconds), 0) / 1000, 10 ** 6))

    # std.http

    def http(self, address, text=None):
        """Return ``(status, answer)``. The status is 0 when there is no answer."""
        if urlsplit(address).scheme not in ('http', 'https'):
            raise HostError(f'An address starts with https:// or http://, but this is "{address}"')
        headers = {'User-Agent': 'Mythos'}
        if text is not None:
            is_json = text.lstrip()[:1] in ('{', '[')
            headers['Content-Type'] = 'application/json' if is_json else 'text/plain; charset=utf-8'
        try:
            request = Request(address, None if text is None else text.encode(), headers)
            with urlopen(request, timeout=SECONDS) as answer:
                content = answer.read(MAX_ANSWER + 1)
                if len(content) > MAX_ANSWER:
                    raise HostError(f'The answer of {address} is too big')
                charset = answer.headers.get_content_charset('utf-8')
                return answer.status, content.decode(charset, 'replace')
        except HTTPError as error:
            error.close()
            return error.code, error.reason
        except (URLError, OSError) as error:
            return 0, str(getattr(error, 'reason', error))
        except (ValueError, LookupError, HTTPException) as error:
            raise HostError(f"{address} can't be asked: {error}")

    def http_get(self, address, text=None):
        status, answer = self.http(address, text)
        if not status:
            raise HostError(f'No answer from {address} ({answer})')
        if status >= 400:
            raise HostError(f'{address} answered with error {status}, {answer}')
        return answer

    http_post = http_get

    def http_status(self, address):
        return self.http(address)[0]


class LockedComputer(Computer):
    """Only has the files in its own folder, and little of everything else."""

    MAX_FILES = 50
    MAX_SIZE = 1_000_000  # bytes, for all files together
    MAX_SLEEP = 5_000  # milliseconds
    PART = re.compile(r'(?!(con|prn|aux|nul|com\d|lpt\d)(\.|$))[\w-]([\w .()-]{0,58}[\w()-])?', re.IGNORECASE)

    def path(self, text):
        # Only plain names, so there is no way to say something outside of it
        parts = [] if text == '.' else text.removesuffix('/').split('/')
        if len(parts) > 5 or not all(self.PART.fullmatch(part) for part in parts):
            raise HostError(f'"{text}" can\'t be used here. Use a plain name, like "notes.txt"')
        return self.folder.joinpath(*parts)

    def files_write(self, text, content, mode='w'):
        path = self.path(text)
        others = [file for file in self.folder.rglob('*') if file.is_file() and (mode == 'a' or file != path)]
        size = sum(file.stat().st_size for file in others) + len(content.encode())
        if size > self.MAX_SIZE or len(others) >= self.MAX_FILES and not path.exists():
            raise HostError(f'There is only room for {self.MAX_FILES} files here, '
                f'and {self.MAX_SIZE:,} bytes in all of them together')
        super().files_write(text, content, mode)

    def os_folder(self):
        return '/'

    def os_variable(self, name):
        raise HostError("The settings of this computer can't be read here")

    def time_sleep(self, milliseconds):
        if int(milliseconds) > self.MAX_SLEEP:
            raise HostError(f'A program can sleep for {self.MAX_SLEEP} milliseconds at most here')
        super().time_sleep(milliseconds)

    def http(self, address, text=None):
        raise HostError('std.http is turned off here. It works with the myth command on your own computer')


class trouble:
    """Say what is wrong with a file in plain words."""

    def __init__(self, name, action):
        self.name, self.action = name, action

    def __enter__(self):
        pass

    def __exit__(self, kind, error, trace):
        if isinstance(error, FileNotFoundError):
            raise HostError(f'There is no file or folder "{self.name}"') from None
        if isinstance(error, UnicodeDecodeError):
            raise HostError(f'"{self.name}" is not a text file') from None
        if isinstance(error, (OSError, ValueError)):
            why = getattr(error, 'strerror', None) or error
            raise HostError(f'"{self.name}" can\'t be {self.action}: {why}') from None
