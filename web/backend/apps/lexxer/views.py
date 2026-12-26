"""
What the page asks for. All the work is done by myth, this only passes it on.
"""
from django.http import HttpResponse, StreamingHttpResponse
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import runs


def flatten(errors):
    """The messages in what a serializer says is wrong, however deep they are."""
    if isinstance(errors, (dict, list)):
        parts = errors.values() if isinstance(errors, dict) else errors
        return [message for part in parts for message in flatten(part)]
    return [str(errors)]


class SourceView(APIView):
    """
    Takes the source text of a program and answers something about it. What the
    answer looks like is in myth/page.mjs.
    """
    action = None
    # Open to everyone, so a session cookie from /admin/ shouldn't matter
    authentication_classes = []
    permission_classes = []

    class InputSerializer(serializers.Serializer):
        # Spaces at the start count for the line and column of an error
        raw_data = serializers.CharField(
            required=False, allow_blank=True, default='', trim_whitespace=False,
            max_length=100_000)
        name = serializers.CharField(required=False, default='main', max_length=255)
        # The other files that are open, for SUMMON: {name: text}
        files = serializers.DictField(
            required=False, default=dict, child=serializers.CharField(
                allow_blank=True, trim_whitespace=False, max_length=100_000))

        def validate_files(self, files):
            if len(files) > 50 or sum(map(len, files.values())) > 300_000:
                raise serializers.ValidationError('These files are too big to compile together')
            return files

    def post(self, request):
        serializer = self.InputSerializer(data=request.data)
        if not serializer.is_valid():
            return self.refuse(serializer.errors)
        data = serializer.validated_data
        try:
            return self.answer(source=data.pop('raw_data'), **data)
        except runs.NoAnswer as error:
            return self.refuse(str(error), status.HTTP_503_SERVICE_UNAVAILABLE)

    def answer(self, **request):
        return HttpResponse(runs.ask(action=self.action, **request), content_type='application/json')

    def refuse(self, errors, code=status.HTTP_400_BAD_REQUEST):
        errors = [
            {'code': 'request', 'file': None, 'line': 0, 'char_line': 0, 'message': message}
            for message in flatten(errors)]
        return Response({'success': False, 'errors': errors, 'warnings': [], 'data': None}, status=code)


class LexxerCompileView(SourceView):
    """Compiles a program, without running it."""
    action = 'compile'


class LexxerCheckView(SourceView):
    """Finds errors and warnings while someone is typing."""
    action = 'check'


class LexxerFormatView(SourceView):
    """Tidies the spacing of a program that has no syntax errors."""
    action = 'format'


class LexxerRunView(SourceView):
    """
    Compiles a program and runs it. The answer comes bit by bit, with a line of
    JSON for each thing that happens: first what the compiler made of it, then
    what the program does.
    """

    class InputSerializer(SourceView.InputSerializer):
        # What std.files can read: {"notes.txt": text}
        saved = serializers.DictField(
            required=False, default=dict, child=serializers.CharField(
                allow_blank=True, trim_whitespace=False, max_length=1_000_000))

    def answer(self, **request):
        response = StreamingHttpResponse(runs.stream(**request), content_type='application/x-ndjson')
        # So that what stands between here and the page doesn't save it up
        response['Cache-Control'] = 'no-cache'
        response['X-Accel-Buffering'] = 'no'
        return response


class LexxerAnswerView(APIView):
    """Takes what someone typed for an OFFER, to the program that waits for it."""
    authentication_classes = []
    permission_classes = []

    class InputSerializer(serializers.Serializer):
        text = serializers.CharField(allow_blank=True, trim_whitespace=False, max_length=10_000)

    def post(self, request, run):
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        is_waiting = runs.answer(str(run), serializer.validated_data['text'])
        return Response(status=status.HTTP_204_NO_CONTENT if is_waiting else status.HTTP_404_NOT_FOUND)
