import base64

from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .generate.myth.compiler import check_source, compile_source, format_source


def flatten(errors):
    """The messages in what a serializer says is wrong, however deep they are."""
    if isinstance(errors, (dict, list)):
        parts = errors.values() if isinstance(errors, dict) else errors
        return [message for part in parts for message in flatten(part)]
    return [str(errors)]


class SourceView(APIView):
    """Takes the source text of a program and answers something about it."""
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

    class ErrorSerializer(serializers.Serializer):
        code = serializers.CharField()
        file = serializers.CharField()
        line = serializers.IntegerField()
        char_line = serializers.IntegerField()
        message = serializers.CharField()

    def post(self, request, *args, **kwargs):
        serializer = self.InputSerializer(data=request.data)
        if not serializer.is_valid():
            errors = [
                {'code': 'request', 'file': None, 'line': 0, 'char_line': 0, 'message': message}
                for message in flatten(serializer.errors)]
            return Response({'success': False, 'errors': errors, 'warnings': [], 'data': None},
                status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        errors, warnings, data = self.answer(data['raw_data'], data['name'], data['files'])
        return Response({
            'success': not errors,
            'errors': self.ErrorSerializer(errors, many=True).data,
            'warnings': self.ErrorSerializer(warnings, many=True).data,
            'data': data,
        })

    def answer(self, source, name, files):
        """Return ``(errors, warnings, data)``."""
        raise NotImplementedError


class LexxerCompileView(SourceView):
    """
    Compiles a program. The browser is what runs it, so nothing a visitor
    writes is ever executed on the server.
    """

    class LexOutputSerializer(serializers.Serializer):
        type = serializers.CharField()
        value = serializers.CharField()
        description = serializers.CharField()
        lineno = serializers.IntegerField()
        char_line = serializers.IntegerField()

    class StepSerializer(serializers.Serializer):
        name = serializers.CharField()
        detail = serializers.CharField()
        milliseconds = serializers.FloatField()
        success = serializers.BooleanField()

    def answer(self, source, name, files):
        result = compile_source(source, name, files)
        return result.errors, result.warnings, {
            'files': result.files,  # an error while running says which by number
            'steps': self.StepSerializer(result.steps, many=True).data,
            'lexical': self.LexOutputSerializer(result.tokens, many=True).data,
            'syntax': not any(error.code in ('lexical', 'syntax') for error in result.errors),
            'wasm': base64.b64encode(result.wasm).decode() if result.wasm else None,
            'wat': result.wat,
        }


class LexxerCheckView(SourceView):
    """Finds errors and warnings while someone is typing."""

    def answer(self, source, name, files):
        result = check_source(source, name, files)
        return result.errors, result.warnings, None


class LexxerFormatView(SourceView):
    """Tidies the spacing of a program that has no syntax errors."""

    def answer(self, source, name, files):
        formatted, errors = format_source(source, name)
        return errors, [], {'formatted': formatted}
