import base64
import json
import threading
import unittest
import uuid
from unittest.mock import patch

from django.test import SimpleTestCase

from backend.apps.lexxer import runs
from myth.tests.runner import NODE, olympus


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


@unittest.skipUnless(NODE, 'Node.js is needed to run compiled programs')
class RunTests(SimpleTestCase):

    def start(self, source, **more):
        response = self.client.post('/api/lexxer/run/', {'raw_data': source, **more}, content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.addCleanup(response.close)
        lines = (json.loads(line) for line in response.streaming_content if line.strip())
        return next(lines), lines

    def answer(self, run, text):
        return self.client.post(f'/api/lexxer/run/{run}/answer/', {'text': text},
            content_type='application/json').status_code

    def test_a_program(self):
        compiled, events = self.start('SUMMON "std.files"; ' + olympus('''
            SONG who; OFFER(who); ECHO("Hi " + who + std.files.read("a.txt")); OFFER(who);
            std.files.write("b/c.txt", who); std.files.remove("old.txt");'''),
            saved={'a.txt': '!\n', 'old.txt': '', 'same.txt': 'x'})
        self.assertEqual((compiled['type'], compiled['errors']), ('compiled', []))
        self.assertEqual(compiled['data']['steps'][0]['name'], 'Lexer')
        self.assertNotIn('wasm', compiled['data'])
        self.assertEqual(next(events), {'type': 'offer'})
        self.assertEqual(self.answer(compiled['run'], 'Zoë "'), 204)
        self.assertEqual(next(events), {'type': 'echo', 'text': 'Hi Zoë "!\n'})
        self.assertEqual(next(events), {'type': 'offer'})
        self.assertEqual(self.answer(compiled['run'], ''), 204)
        self.assertEqual(list(events), [{'type': 'done', 'saved': {'b/c.txt': '', 'old.txt': None}}])
        self.assertEqual(self.answer(compiled['run'], 'late'), 404)
        self.assertFalse((runs.FOLDER / compiled['run']).exists())

    def test_a_program_that_does_not_compile(self):
        compiled, events = self.start(olympus('ECHO(x);'))
        self.assertEqual((compiled['run'], len(compiled['errors']), list(events)), (None, 1, []))

    def test_a_program_that_fails(self):
        _, events = self.start('SUMMON "io";' + olympus('ECHO(half(0));'), name='play', files={
            'io': 'QUEST half(GOLD n) REWARD GOLD |<|\nBESTOW 1 / n; |>|'})
        self.assertEqual(list(events), [{'type': 'failed', 'message': "Can't divide by zero", 'file': 'io',
            'line': 2, 'char_line': 10, 'saved': {}}])
        for files in ({'../a': ''}, {'a': 'x' * 600_000, 'b': 'x' * 600_000}):
            [event] = self.start(olympus(''), saved=files)[1]
            self.assertEqual(event['type'], 'failed')
        _, events = self.start('SUMMON "std.http";' + olympus('ECHO(std.http.get("http://localhost"));'))
        self.assertIn('turned off here', next(events)['message'])

    def test_when_nobody_listens(self):
        response = self.client.post('/api/lexxer/run/', {'raw_data': olympus('SONG x; OFFER(x);')},
            content_type='application/json')
        lines = iter(response.streaming_content)
        folder = runs.FOLDER / json.loads(next(lines))['run']
        next(lines)
        self.assertTrue(folder.exists())
        response.close()
        self.assertFalse(folder.exists())

    def test_limits(self):
        with patch.object(runs, 'places', threading.BoundedSemaphore(1)):
            _, waiting = self.start(olympus('SONG x; OFFER(x);'))
            next(waiting)
            [event] = self.start(olympus(''))[1]
            self.assertIn('Too many programs', event['message'])
        with self.settings(MYTH_SECONDS=1):
            [event] = self.start(olympus('PROPHECY (BLESSED) |<| GOLD _x; |>|'))[1]
            self.assertIn('Stopped after 1 second', event['message'])
        with self.settings(MYTH_PATIENCE=0.1):
            *_, event = self.start(olympus('SONG x; OFFER(x);'))[1]
            self.assertIn('there was no answer', event['message'])

    def test_requests_that_are_not_accepted(self):
        self.assertEqual(self.client.post('/api/lexxer/run/', {'saved': 'x'}, content_type='application/json').status_code, 400)
        self.assertEqual(self.answer(uuid.uuid4(), 'x'), 404)
        self.assertEqual(self.answer('..', 'x'), 404)
        self.assertEqual(self.answer(uuid.uuid4(), None), 400)


class AddressTests(SimpleTestCase):

    def test_missing_files_are_not_the_page(self):
        for address in ('/static/js/old.js', '/api/nope/'):
            self.assertEqual(self.client.get(address).status_code, 404)
