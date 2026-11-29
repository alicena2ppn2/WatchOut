import base64
import io
import json
from urllib.error import URLError

import pytest

from app.ai import ollama
from app.schemas import PreprocessingFrame
from app.services import storage


def test_ollama_sends_images_and_reads_completed_response(monkeypatch):
    image = storage.resolve('frames/transport.jpg')
    image.parent.mkdir(parents=True, exist_ok=True)
    image.write_bytes(b'jpeg-test-bytes')
    frame = PreprocessingFrame(frame_id='f', segment_id='s', timestamp_sec=1,
                               storage_key='frames/transport.jpg')

    def serve(request, timeout):
        payload = json.loads(request.data)
        assert request.full_url.endswith('/api/chat')
        assert base64.b64decode(payload['messages'][0]['images'][0]) == image.read_bytes()
        assert payload['messages'][0]['content'] == 'analyze'
        assert payload['stream'] is False
        assert payload['think'] is False
        assert payload['format']['type'] == 'array'
        return io.BytesIO(json.dumps({'done': True, 'message': {'content': '[]'}}).encode())

    monkeypatch.setattr(ollama, 'urlopen', serve)
    assert ollama.generate('analyze', [frame]) == '[]'


def test_ollama_connection_error_is_actionable(monkeypatch):
    image = storage.resolve('frames/error.jpg')
    image.parent.mkdir(parents=True, exist_ok=True)
    image.write_bytes(b'jpeg-test-bytes')
    frame = PreprocessingFrame(frame_id='f', segment_id='s', timestamp_sec=1,
                               storage_key='frames/error.jpg')

    def disconnected(*args, **kwargs):
        raise URLError('connection refused')

    monkeypatch.setattr(ollama, 'urlopen', disconnected)
    with pytest.raises(RuntimeError, match='Ollama 연결 실패'):
        ollama.generate('analyze', [frame])
