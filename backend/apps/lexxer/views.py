import base64

from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .generate.myth.compiler import compile_source


class LexxerExecuteView(APIView):
    """
    Compiles a Mythos program. The browser is what runs it, so nothing a
    visitor writes is ever executed on the server.
    """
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

    class LexOutputSerializer(serializers.Serializer):
        type = serializers.CharField()
        value = serializers.CharField()
        description = serializers.CharField()
        lineno = serializers.IntegerField()
        char_line = serializers.IntegerField()

    def post(self, request, *args, **kwargs):
        serializer = self.InputSerializer(data=request.data)
        if not serializer.is_valid():
            errors = [
                {'code': 'request', 'line': 0, 'char_line': 0, 'message': str(message)}
                for messages in serializer.errors.values() for message in messages]
            return Response({'success': False, 'errors': errors, 'data': None},
                status=status.HTTP_400_BAD_REQUEST)

        result = compile_source(serializer.validated_data['raw_data'])
        codes = {error.code for error in result.errors}
        return Response({
            'success': not result.errors,
            'errors': self.ErrorSerializer(result.errors, many=True).data,
            'data': {
                'lexical': self.LexOutputSerializer(result.tokens, many=True).data,
                'syntax': not codes & {'lexical', 'syntax'},
                'wasm': base64.b64encode(result.wasm).decode() if result.wasm else None,
                'wat': result.wat,
            },
        })
