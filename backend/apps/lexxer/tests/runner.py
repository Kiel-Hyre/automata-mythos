"""
Compiles Mythos programs and runs them in Node, for the tests.
"""
import base64
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from backend.apps.lexxer.generate.myth.compiler import compile_source

NODE = shutil.which('node')


def olympus(body, summon=None):
    first = f'SUMMON "{summon}"; ' if summon else ''
    return first + 'OLYMPUS |<|\n' + body + '\n|>|\n'


@unittest.skipUnless(NODE, 'Node.js is needed to run compiled programs')
class RunTestCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.node = subprocess.Popen(
            [NODE, str(Path(__file__).with_name('run.mjs'))], text=True,
            encoding='utf-8', stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        cls.addClassCleanup(cls.stop_node)

    @classmethod
    def stop_node(cls):
        cls.node.stdin.close()
        cls.node.wait(timeout=10)
        cls.node.stdout.close()

    def run_program(self, source, *inputs, files=None):
        result = compile_source(source, files=files)
        self.assertEqual(result.errors, [])
        self.node.stdin.write(json.dumps({
            'wasm': base64.b64encode(result.wasm).decode(), 'inputs': inputs}) + '\n')
        self.node.stdin.flush()
        return json.loads(self.node.stdout.readline())

    def assertPrints(self, source, *lines, inputs=(), files=None):
        answer = self.run_program(source, *inputs, files=files)
        self.assertIsNone(answer['error'], answer)
        self.assertEqual(answer['output'], list(lines))

    def assertFails(self, source, message, line, inputs=(), files=None, file=0):
        answer = self.run_program(source, *inputs, files=files)
        self.assertIn(message, answer['error'] or 'nothing went wrong')
        self.assertEqual((answer['file'], answer['line']), (file, line))
