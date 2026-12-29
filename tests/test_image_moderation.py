from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from unittest.mock import Mock, patch

from products.moderation import moderate_product_image


def _img_bytes(fmt='PNG', color='green'):
    from io import BytesIO
    from PIL import Image
    buf = BytesIO()
    Image.new('RGB', (20, 20), color).save(buf, format=fmt)
    return buf.getvalue()


@override_settings(LANGUAGE_CODE="en")
class ImageModerationTests(TestCase):
    def _upload(self, name='crop.png', content=None, content_type='image/png'):
        return SimpleUploadedFile(name, content or _img_bytes(), content_type=content_type)

    def test_invalid_image_rejected(self):
        bad = self._upload(name='bad.png', content=b'not-an-image')
        with self.assertRaises(Exception) as ctx:
            moderate_product_image(bad)
        self.assertIn('valid image', str(ctx.exception).lower())

    @override_settings(OPENAI_API_KEY='', IMAGE_MODERATION_REQUIRED=False)
    def test_allows_when_no_key_and_not_required(self):
        moderate_product_image(self._upload())  # no raise

    @override_settings(OPENAI_API_KEY='', IMAGE_MODERATION_REQUIRED=True)
    def test_blocks_when_no_key_but_required(self):
        with self.assertRaises(Exception) as ctx:
            moderate_product_image(self._upload())
        self.assertIn('temporarily unavailable', str(ctx.exception).lower())

    @override_settings(OPENAI_API_KEY='test-key', IMAGE_MODERATION_REQUIRED=True)
    def test_blocks_sexual_content(self):
        mod = Mock(); mod.raise_for_status=Mock(); mod.json.return_value={'results':[{'flagged':True,'categories':{'sexual':True}}]}
        with patch('products.moderation.requests.post', return_value=mod) as post:
            with self.assertRaises(Exception) as ctx:
                moderate_product_image(self._upload())
        self.assertIn('cannot be posted', str(ctx.exception).lower())
        self.assertIn('/moderations', post.call_args.args[0])

    @override_settings(OPENAI_API_KEY='test-key', IMAGE_MODERATION_REQUIRED=True)
    def test_blocks_non_agriculture_political(self):
        mod = Mock(); mod.raise_for_status=Mock(); mod.json.return_value={'results':[{'flagged':False,'categories':{}}]}
        chat = Mock(); chat.raise_for_status=Mock(); chat.json.return_value={'choices':[{'message':{'content':'BLOCKED'}}]}
        with patch('products.moderation.requests.post', side_effect=[mod, chat]):
            with self.assertRaises(Exception) as ctx:
                moderate_product_image(self._upload())
        self.assertIn('not clearly related to agriculture', str(ctx.exception).lower())

    @override_settings(OPENAI_API_KEY='test-key', IMAGE_MODERATION_REQUIRED=True)
    def test_allows_agriculture_image(self):
        mod = Mock(); mod.raise_for_status=Mock(); mod.json.return_value={'results':[{'flagged':False,'categories':{}}]}
        chat = Mock(); chat.raise_for_status=Mock(); chat.json.return_value={'choices':[{'message':{'content':'AGRICULTURE'}}]}
        with patch('products.moderation.requests.post', side_effect=[mod, chat]):
            moderate_product_image(self._upload())  # no raise

    @override_settings(OPENAI_API_KEY='test-key', IMAGE_MODERATION_REQUIRED=True)
    def test_api_error_blocks_when_required(self):
        import requests
        with patch('products.moderation.requests.post', side_effect=requests.RequestException('boom')):
            with self.assertRaises(Exception) as ctx:
                moderate_product_image(self._upload())
        self.assertIn('could not be completed', str(ctx.exception).lower())

    def test_default_classification_model_is_gpt6_luna(self):
        from django.conf import settings
        self.assertEqual(settings.IMAGE_CLASSIFICATION_MODEL, 'gpt-6-luna')

    @override_settings(OPENAI_API_KEY='test-key', IMAGE_MODERATION_REQUIRED=True)
    def test_classification_payload_uses_max_completion_tokens(self):
        mod = Mock(); mod.raise_for_status = Mock(); mod.json.return_value = {'results': [{'flagged': False, 'categories': {}}]}
        chat = Mock(); chat.raise_for_status = Mock(); chat.json.return_value = {'choices': [{'message': {'content': 'AGRICULTURE'}}]}
        with patch('products.moderation.requests.post', side_effect=[mod, chat]) as post:
            moderate_product_image(self._upload())
        chat_payload = post.call_args_list[1].kwargs['json']
        self.assertEqual(chat_payload['model'], 'gpt-6-luna')
        self.assertEqual(chat_payload.get('reasoning_effort'), 'none')
        self.assertIn('max_completion_tokens', chat_payload)
        self.assertNotIn('max_tokens', chat_payload)
        self.assertNotIn('temperature', chat_payload)

    @override_settings(OPENAI_API_KEY='test-key', IMAGE_MODERATION_REQUIRED=True)
    def test_classification_falls_back_when_reasoning_effort_rejected(self):
        import requests
        mod = Mock(); mod.raise_for_status = Mock(); mod.json.return_value = {'results': [{'flagged': False, 'categories': {}}]}
        bad = Mock()
        err = requests.HTTPError('bad request')
        err.response = Mock(status_code=400)
        bad.raise_for_status.side_effect = err
        chat = Mock(); chat.raise_for_status = Mock(); chat.json.return_value = {'choices': [{'message': {'content': 'AGRICULTURE'}}]}
        with patch('products.moderation.requests.post', side_effect=[mod, bad, chat]) as post:
            moderate_product_image(self._upload())
        fallback_payload = post.call_args_list[2].kwargs['json']
        self.assertNotIn('reasoning_effort', fallback_payload)
        self.assertIn('max_completion_tokens', fallback_payload)

    @override_settings(OPENAI_API_KEY='test-key', IMAGE_MODERATION_REQUIRED=True)
    def test_classification_falls_back_to_max_tokens_on_legacy_400(self):
        import requests
        mod = Mock(); mod.raise_for_status = Mock(); mod.json.return_value = {'results': [{'flagged': False, 'categories': {}}]}
        def bad_400(*args, **kwargs):
            m = Mock()
            err = requests.HTTPError('bad request')
            err.response = Mock(status_code=400)
            m.raise_for_status.side_effect = err
            return m
        chat = Mock(); chat.raise_for_status = Mock(); chat.json.return_value = {'choices': [{'message': {'content': 'AGRICULTURE'}}]}
        with patch('products.moderation.requests.post', side_effect=[mod, bad_400(), bad_400(), chat]) as post:
            moderate_product_image(self._upload())
        fallback_payload = post.call_args_list[3].kwargs['json']
        self.assertIn('max_tokens', fallback_payload)
        self.assertNotIn('max_completion_tokens', fallback_payload)

    @override_settings(OPENAI_API_KEY='test-key', IMAGE_MODERATION_REQUIRED=True)
    def test_not_agriculture_phrase_is_not_treated_as_allowed(self):
        mod = Mock(); mod.raise_for_status = Mock(); mod.json.return_value = {'results': [{'flagged': False, 'categories': {}}]}
        chat = Mock(); chat.raise_for_status = Mock(); chat.json.return_value = {'choices': [{'message': {'content': 'NOT AGRICULTURE'}}]}
        with patch('products.moderation.requests.post', side_effect=[mod, chat]):
            with self.assertRaises(Exception) as ctx:
                moderate_product_image(self._upload())
        self.assertIn('not clearly related to agriculture', str(ctx.exception).lower())

    @override_settings(OPENAI_API_KEY='test-key', IMAGE_MODERATION_REQUIRED=True)
    def test_classification_does_not_retry_auth_error(self):
        import requests
        mod = Mock(); mod.raise_for_status = Mock(); mod.json.return_value = {'results': [{'flagged': False, 'categories': {}}]}
        unauth = Mock()
        err = requests.HTTPError('unauthorized')
        err.response = Mock(status_code=401)
        unauth.raise_for_status.side_effect = err
        with patch('products.moderation.requests.post', side_effect=[mod, unauth]) as post:
            with self.assertRaises(Exception) as ctx:
                moderate_product_image(self._upload())
        self.assertIn('could not be completed', str(ctx.exception).lower())
        self.assertEqual(post.call_count, 2)
