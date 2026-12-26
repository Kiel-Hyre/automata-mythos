import base64

from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .generate.myth.compiler import check_source, compile_source, format_source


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

    class ErrorSerializer(serializers.Serializer):
        code = serializers.CharField()
        line = serializers.IntegerField()
        char_line = serializers.IntegerField()
        message = serializers.CharField()

    def post(self, request, *args, **kwargs):
        serializer = self.InputSerializer(data=request.data)
        if not serializer.is_valid():
            errors = [
                {'code': 'request', 'line': 0, 'char_line': 0, 'message': str(message)}
                for messages in serializer.errors.values() for message in messages]
            return Response({'success': False, 'errors': errors, 'warnings': [], 'data': None},
                status=status.HTTP_400_BAD_REQUEST)

        errors, warnings, data = self.answer(serializer.validated_data['raw_data'])
        return Response({
            'success': not errors,
            'errors': self.ErrorSerializer(errors, many=True).data,
            'warnings': self.ErrorSerializer(warnings, many=True).data,
            'data': data,
        })

    def answer(self, source):
        """Return ``(errors, warnings, data)``."""
        raise NotImplementedError


class LexxerExecuteView(SourceView):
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

    def answer(self, source):
        result = compile_source(source)
        return result.errors, result.warnings, {
            'steps': self.StepSerializer(result.steps, many=True).data,
            'lexical': self.LexOutputSerializer(result.tokens, many=True).data,
            'syntax': not any(error.code in ('lexical', 'syntax') for error in result.errors),
            'wasm': base64.b64encode(result.wasm).decode() if result.wasm else None,
            'wat': result.wat,
        }


class LexxerCheckView(SourceView):
    """Finds errors and warnings while someone is typing."""

    def answer(self, source):
        _, result = check_source(source)
        return result.errors, result.warnings, None


class LexxerFormatView(SourceView):
    """Tidies the spacing of a program that has no syntax errors."""

    def answer(self, source):
        formatted, errors = format_source(source)
        return errors, [], {'formatted': formatted}
