"""
Every program in the documents has to work, and to show what the text says.
"""
import re
from pathlib import Path

from backend.apps.lexxer.generate.myth.compiler import check_source, compile_source

from .runner import RunTestCase, olympus

ROOT = Path(__file__).resolve().parents[4]
BLOCK = re.compile(r'```mythos\n(.*?)```', re.DOTALL)
FILE_NAME = re.compile(r'\?\? (\w+)\.myth\n')
SHOWS = re.compile(r'ECHO\(.*\);.*?(?:\?\? *(.*))?$', re.MULTILINE)


class DocsTests(RunTestCase):

    def test_every_program(self):
        documents = [ROOT / 'README.md', *(ROOT / 'docs').glob('*.md')]
        count = 0
        for path in documents:
            blocks = BLOCK.findall(path.read_text(encoding='utf-8'))
            # A block that starts with ?? heroes.myth is a file for the others
            files = {
                match[1]: block for block in blocks if (match := FILE_NAME.match(block))}
            for block in blocks:
                with self.subTest(f'{path.name}: {block[:60]}'):
                    self.check_block(block, files)
                    count += 1
        self.assertGreater(count, 30)

    def check_block(self, block, files):
        # The same choice as in src/guide.js, where these open in the editor
        if 'OLYMPUS |<|' not in block:
            if FILE_NAME.match(block) or re.search(r'^(QUEST|CHEST)\b', block, re.MULTILINE):
                self.assertEqual(check_source(block, files=files).errors, [])
                return
            block = olympus(block)
        self.assertEqual(compile_source(block, files=files).errors, [])
        answer = self.run_program(block, '20', files=files)
        self.assertIsNone(answer['error'])
        shown = SHOWS.findall(block)
        if shown and all(shown):
            self.assertEqual(' '.join(answer['output']), ' '.join(shown))
