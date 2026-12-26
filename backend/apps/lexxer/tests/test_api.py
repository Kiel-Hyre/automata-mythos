import base64
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase

from .runner import olympus


class ApiTests(SimpleTestCase):

    def execute(self, source, status=200, action='compile', **more):
        response = self.client.post(f'/api/lexxer/{action}/', {'raw_data': source, **more},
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

    def test_steps(self):
        def steps(source):
            return [(step['name'], step['detail'], step['success'])
                for step in self.execute(source)['data']['steps']]

        size = len(base64.b64decode(self.execute(olympus(''))['data']['wasm']))
        self.assertEqual(steps(olympus('')), [
            ('Lexer', '3 tokens', True), ('Parser', 'syntax tree with 1 node', True),
            ('Checker', 'names and types fit', True), ('Optimizer', 'nothing to improve', True),
            ('Code generator', f'{size:,} bytes of WebAssembly', True)])
        self.assertEqual(steps(olympus('ECHO(x + y);'))[2:], [('Checker', '2 errors', False)])
        self.assertEqual(steps(olympus('GOLD = 1;'))[1:], [('Parser', '1 error', False)])
        self.assertEqual(steps('@'), [('Lexer', '1 error', False)])

    def test_check(self):
        answer = self.execute(olympus('GOLD x;'), action='check')
        self.assertEqual((answer['success'], answer['errors'], answer['data']), (True, [], None))
        self.assertEqual(answer['warnings'], [{
            'code': 'warning', 'file': 'main', 'line': 2, 'char_line': 6, 'message': "'x' is never used"}])
        self.assertTrue(self.execute('', action='check')['success'])
        self.assertFalse(self.execute('GOLD', action='check')['success'])

    def test_several_files(self):
        files = {'gods': 'PANDORA SONG KING = "Zeus";', 'other': '@'}
        answer = self.execute(olympus('ECHO(KING);', 'gods'), name='play', files=files)
        self.assertEqual(answer['errors'], [])
        self.assertEqual(answer['data']['files'], ['play', 'gods'])
        for action in ('compile', 'execute', 'check'):  # execute is the old name of compile
            answer = self.execute(olympus('ECHO(KIN);', 'gods'), name='play', files=files, action=action)
            self.assertEqual(answer['errors'][0]['file'], 'play')
            answer = self.execute(olympus('', 'other'), name='play', files=files, action=action)
            self.assertEqual(answer['errors'][0]['file'], 'other')

    def test_files_that_are_not_accepted(self):
        for files in ('text', {'a': 1.5, 'b': {}}, {'a': '?' * 100_001},
                {str(i): '?' * 90_000 for i in range(4)}, {str(i): '' for i in range(51)}):
            answer = self.execute(olympus(''), status=400, files=files)
            self.assertEqual({type(error['message']) for error in answer['errors']}, {str})

    def test_format(self):
        answer = self.execute('OLYMPUS|<|ECHO( 1 );|>|', action='format')
        self.assertEqual(answer['data']['formatted'], 'OLYMPUS |<|\n  ECHO(1);\n|>|\n')
        answer = self.execute('OLYMPUS|<|ECHO( 1 );', action='format')
        self.assertEqual((answer['success'], answer['data']['formatted']), (False, None))

    def test_a_bad_program(self):
        answer = self.execute('\n\n  ' + olympus('ECHO(x);'))
        self.assertFalse(answer['success'])
        self.assertEqual(answer['errors'], [{
            'code': 'semantic', 'file': 'main', 'line': 4, 'char_line': 6, 'message': "'x' is not declared"}])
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


class AddressTests(SimpleTestCase):

    def test_missing_files_are_not_the_page(self):
        for address in ('/static/js/old.js', '/api/nope/'):
            self.assertEqual(self.client.get(address).status_code, 404)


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
            self.source = path.read_text(encoding='utf-8')
        return out.getvalue(), err.getvalue()

    def test_command(self):
        self.assertIn('names and types fit', self.myth(olympus(''))[0])
        self.assertIn("2:6 warning: 'x' is never used", self.myth(olympus('GOLD x;'))[1])
        self.assertTrue(self.myth(olympus(''), '--wat')[0].startswith('(module'))
        self.assertIn("program.myth:2:6 semantic: 'x' is not declared", self.myth(olympus('ECHO(x);'))[1])

    def test_format(self):
        self.assertIn('formatted', self.myth('OLYMPUS|<||>|', '--format')[1])
        self.assertEqual(self.source, 'OLYMPUS |<| |>|\n')
        self.assertNotIn('formatted', self.myth('OLYMPUS |<| |>|\n', '--format')[1])
        self.myth('OLYMPUS|<|', '--format')
        self.assertEqual(self.source, 'OLYMPUS|<|')
