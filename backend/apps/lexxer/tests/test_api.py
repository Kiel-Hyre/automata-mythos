import base64
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase

from .runner import olympus


class ExecuteTests(SimpleTestCase):

    def execute(self, source, status=200):
        response = self.client.post('/api/lexxer/execute/', {'raw_data': source},
            content_type='application/json')
        self.assertEqual(response.status_code, status)
        return response.json()

    def test_a_good_program(self):
        answer = self.execute(olympus('ECHO("hi");'))
        self.assertTrue(answer['success'])
        self.assertEqual(answer['errors'], [])
        self.assertTrue(answer['data']['syntax'])
        self.assertEqual(base64.b64decode(answer['data']['wasm'])[:4], b'\0asm')
        self.assertTrue(answer['data']['wat'].startswith('(module'))
        self.assertEqual(answer['data']['lexical'][0], {
            'type': 'OLYMPUS', 'value': 'OLYMPUS', 'description': 'reserved word',
            'lineno': 1, 'char_line': 1})

    def test_a_bad_program(self):
        answer = self.execute('\n\n  ' + olympus('ECHO(x);'))
        self.assertFalse(answer['success'])
        self.assertEqual(answer['errors'], [{
            'code': 'semantic', 'line': 4, 'char_line': 6, 'message': "'x' is not declared"}])
        self.assertTrue(answer['data']['syntax'])
        self.assertIsNone(answer['data']['wasm'])
        self.assertEqual(answer['data']['lexical'][0]['char_line'], 3)

        self.assertFalse(self.execute('OLYMPUS')['data']['syntax'])

    def test_an_empty_program(self):
        self.assertIn('OLYMPUS', self.execute('')['errors'][0]['message'])

    def test_a_program_that_is_too_long(self):
        answer = self.execute('?' * 100_001, status=400)
        self.assertFalse(answer['success'])
        self.assertIsNone(answer['data'])
        self.assertEqual(answer['errors'][0]['code'], 'request')


class MythCommandTests(SimpleTestCase):

    def myth(self, source, *options):
        out, err = StringIO(), StringIO()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'program.myth'
            path.write_text(source, encoding='utf-8')
            try:
                call_command('myth', str(path), *options, stdout=out, stderr=err)
            except CommandError as error:
                err.write(str(error))
        return out.getvalue(), err.getvalue()

    def test_command(self):
        self.assertIn('no errors', self.myth(olympus(''))[0])
        self.assertTrue(self.myth(olympus(''), '--wat')[0].startswith('(module'))
        self.assertIn("program.myth:2:6 semantic: 'x' is not declared", self.myth(olympus('ECHO(x);'))[1])
