"""
End-to-end verification script for MediNova's Real-Time Gemini AI Chatbot.
Tests:
  1. GET /api/chat/status
  2. POST /api/chat/stream (SSE streaming, event parsing)
  3. Red-flag emergency detection via streaming
  4. Multi-turn context continuity
  5. POST /api/chat/reset
  6. POST /api/chat (sync backwards compatibility)
"""
import os
import sys
import json
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import app

class TestChatStreamE2E(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        self.client = app.test_client()

    def test_01_chat_status_endpoint(self):
        res = self.client.get('/api/chat/status')
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data.decode('utf-8'))
        self.assertEqual(data.get('status'), 'online')
        self.assertIn('has_api_key', data)
        self.assertIn('model', data)
        self.assertIn('engine', data)
        self.assertTrue(data.get('streaming_supported'))

    def test_02_chat_stream_endpoint(self):
        res = self.client.post('/api/chat/stream', 
                               data=json.dumps({'message': 'Hello MediNova'}),
                               content_type='application/json')
        self.assertEqual(res.status_code, 200)
        self.assertIn('text/event-stream', res.content_type)
        
        chunks = []
        is_done = False
        for line in res.data.decode('utf-8').split('\n'):
            line = line.strip()
            if line.startswith('data:'):
                payload_str = line[5:].strip()
                if payload_str:
                    payload = json.loads(payload_str)
                    if payload.get('type') == 'chunk':
                        chunks.append(payload.get('text', ''))
                    elif payload.get('type') == 'done':
                        is_done = True
        
        self.assertTrue(is_done, "Streaming did not complete with type: done")
        full_text = "".join(chunks)
        self.assertTrue(len(full_text) > 0, "No content streamed from /api/chat/stream")

    def test_03_emergency_red_flag_detection(self):
        res = self.client.post('/api/chat/stream',
                               data=json.dumps({'message': 'I have crushing chest pain and shortness of breath!'}),
                               content_type='application/json')
        self.assertEqual(res.status_code, 200)
        
        chunks = []
        is_emergency = False
        for line in res.data.decode('utf-8').split('\n'):
            line = line.strip()
            if line.startswith('data:'):
                payload_str = line[5:].strip()
                if payload_str:
                    payload = json.loads(payload_str)
                    if payload.get('type') == 'chunk':
                        chunks.append(payload.get('text', ''))
                        if payload.get('is_emergency'):
                            is_emergency = True
                    elif payload.get('type') == 'done':
                        if payload.get('is_emergency'):
                            is_emergency = True
        
        full_text = "".join(chunks)
        self.assertTrue(is_emergency or any(k in full_text for k in ['EMERGENCY', '911', '112', '108', 'ADVISORY']),
                        f"Expected emergency warning in response, got: {full_text}")

    def test_04_multi_turn_streaming_session(self):
        with self.client:
            # Turn 1
            res1 = self.client.post('/api/chat/stream',
                                    data=json.dumps({'message': 'My fasting blood glucose is 145 mg/dL'}),
                                    content_type='application/json')
            self.assertEqual(res1.status_code, 200)
            
            # Turn 2: ask follow up with history
            history = [
                {'role': 'user', 'content': 'My fasting blood glucose is 145 mg/dL'},
                {'role': 'assistant', 'content': 'Your blood glucose of 145 mg/dL is above normal fasting levels (70-99 mg/dL).'}
            ]
            res2 = self.client.post('/api/chat/stream',
                                    data=json.dumps({'message': 'What tests should I take next?', 'history': history}),
                                    content_type='application/json')
            self.assertEqual(res2.status_code, 200)
            
            chunks = []
            for line in res2.data.decode('utf-8').split('\n'):
                line = line.strip()
                if line.startswith('data:'):
                    payload_str = line[5:].strip()
                    if payload_str:
                        payload = json.loads(payload_str)
                        if payload.get('type') == 'chunk':
                            chunks.append(payload.get('text', ''))
            full_text = "".join(chunks)
            self.assertTrue(len(full_text) > 0)

    def test_05_chat_reset_endpoint(self):
        with self.client:
            # Send message first to populate session
            self.client.post('/api/chat', data=json.dumps({'message': 'test'}), content_type='application/json')
            # Reset
            res = self.client.post('/api/chat/reset')
            self.assertEqual(res.status_code, 200)
            data = json.loads(res.data.decode('utf-8'))
            self.assertEqual(data.get('status'), 'success')

    def test_06_sync_backward_compatibility(self):
        res = self.client.post('/api/chat',
                               data=json.dumps({'message': 'What is MediNova?'}),
                               content_type='application/json')
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data.decode('utf-8'))
        self.assertIn('reply', data)
        self.assertTrue(len(data['reply']) > 0)

if __name__ == '__main__':
    unittest.main()
