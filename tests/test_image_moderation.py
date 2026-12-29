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
