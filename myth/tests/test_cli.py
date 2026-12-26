import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import myth
from myth.cli import main

from .runner import NODE, olympus

ROOT = Path(myth.__file__).resolve().parents[1]


class CommandTests(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def myth(self, source, *options, **files):
        for name, text in {'program': source, **files}.items():
            path = self.folder / (name.replace('__', '/') + '.myth')
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding='utf-8')
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.code = main([str(self.folder / 'program.myth'), *options])
        self.source = (self.folder / 'program.myth').read_text(encoding='utf-8')
        return out.getvalue(), err.getvalue()

    def test_check(self):
        out, err = self.myth(olympus(''))
        self.assertIn('names and types fit', out)
        self.assertEqual(self.myth(olympus(''), '--compile')[0], out)
        self.assertEqual((self.code, err), (0, ''))
        self.assertIn("2:6 warning: 'x' is never used", self.myth(olympus('GOLD x;'))[1])
        self.assertTrue(self.myth(olympus(''), '--wat')[0].startswith('(module'))
        out, err = self.myth(olympus('ECHO(x);'), '--run')
        self.assertIn("program.myth:2:6 semantic: 'x' is not declared", err)
        self.assertEqual((self.code, out), (1, ''))

    def test_format(self):
        self.assertIn('formatted', self.myth('OLYMPUS|<||>|', '--format')[1])
        self.assertEqual(self.source, 'OLYMPUS |<| |>|\n')
        self.assertNotIn('formatted', self.myth('OLYMPUS |<| |>|\n', '--format')[1])
        self.myth('OLYMPUS|<|', '--format')
        self.assertEqual(self.source, 'OLYMPUS|<|')

    def test_other_files(self):
        out, err = self.myth('SUMMON "gods"; SUMMON "monsters.sea" AS sea;' + olympus('ECHO(KING + sea.fish());'),
            gods='PANDORA SONG KING = "Zeus";', monsters__sea='QUEST fish() REWARD GOLD |<| BESTOW x; |>|')
        self.assertIn(str(Path('monsters/sea.myth')) + ":1:37 semantic: 'x' is not declared", err)
        err = self.myth('SUMMON "god";' + olympus(''))[1]
        self.assertIn("no file named 'god.myth'. Did you mean 'gods'?", err)

    def test_a_file_that_is_not_there(self):
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(main([str(self.folder / 'nope.myth')]), 1)
        self.assertIn("Can't read", err.getvalue())

    def test_without_node(self):
        with patch('myth.run.shutil.which', return_value=None):
            self.assertIn('needs Node.js', self.myth(olympus('ECHO(1);'), '--run')[1])
        self.assertEqual(self.code, 1)

    @unittest.skipUnless(NODE, 'Node.js is needed to run compiled programs')
    def test_run(self):
        """Like someone does it, in a shell and in another folder."""
        self.myth('SUMMON "std.files"; ' + olympus(
            'SONG who; ECHO("Who?"); OFFER(who); ECHO("Hi " + who);\nstd.files.write("who.txt", who);\nOFFER(who);'))

        def shell(text, *options):
            return subprocess.run([sys.executable, '-m', 'myth', 'program.myth', '--run', *options], cwd=self.folder,
                input=text, capture_output=True, encoding='utf-8', timeout=60,
                env={**os.environ, 'PYTHONPATH': str(ROOT), 'PYTHONIOENCODING': 'utf-8'})

        done = shell('Zoë\nmore\n')
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, 'Who?\nHi Zoë\n', ''))
        self.assertEqual((self.folder / 'who.txt').read_text(encoding='utf-8'), 'Zoë')
        done = shell('Zoë\nmore\n', '--compile')
        self.assertRegex(done.stdout, r'Code generator +[\d,]+ bytes of WebAssembly\nWho\?\n')
        done = shell('Zoë\n')
        self.assertEqual((done.returncode, done.stdout), (1, 'Who?\nHi Zoë\n'))
        self.assertIn('nothing left to read', done.stderr)
