"""Offline checks for Listarr's public boundary and sign-in gate, and the Access-gated apps; never contact deployed services."""
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import urllib.error

spec = importlib.util.spec_from_file_location(
    'verify_cloudflare', Path(__file__).with_name('verify-cloudflare.py'))
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


class Response(io.BytesIO):
    def __init__(self, body, status=200, content_type='application/json'):
        super().__init__(body)
        self.code = status
        self.headers = {'Content-Type': content_type}


class PublicBoundaryTests(unittest.TestCase):
    def check(self, path, body, expected=None, status=200, content_type='application/json'):
        with patch.object(verify.urllib.request, 'build_opener') as opener:
            opener.return_value.open.return_value = Response(body, status, content_type)
            result = verify.check_public_app('listarr.thescudders.org', path, expected)
            request = opener.return_value.open.call_args.args[0]
            self.assertFalse(request.has_header('Authorization'))
            self.assertFalse(request.has_header('Cookie'))
            return result['passed']

    def test_pages_require_local_sign_in_redirect(self):
        for location, passed in [('/auth/sign-in?redirectTo=%2F', True),
                                 ('https://evil.example/auth/sign-in', False)]:
            with patch.object(verify.urllib.request, 'build_opener') as opener:
                response = Response(b'', 302)
                response.headers['Location'] = location
                opener.return_value.open.return_value = response
                self.assertEqual(verify.check_app_gate(
                    'listarr.thescudders.org', '/', '/auth/sign-in')['passed'], passed)
        with patch.object(verify.urllib.request, 'build_opener') as opener:
            opener.return_value.open.return_value = Response(b'<html>Directory</html>', 200, 'text/html')
            self.assertFalse(verify.check_app_gate(
                'listarr.thescudders.org', '/', '/auth/sign-in')['passed'])

    def test_health_requires_ok_and_revision(self):
        self.assertTrue(self.check('/api/health', b'{"ok":true,"revision":"abc"}'))
        self.assertFalse(self.check('/api/health', b'{"ok":false,"revision":"abc"}'))
        self.assertFalse(self.check('/api/health', b'{"ok":true}'))

    def test_feed_requires_exact_ids(self):
        expected = [{'id': 438631}]
        self.assertTrue(self.check('/api/feed?ids=438631', json.dumps(expected).encode(), expected))
        self.assertFalse(self.check('/api/feed?ids=438631', b'[]', expected))
        self.assertFalse(self.check('/api/feed?ids=438631', b'<html>Sign in</html>', expected))

    def test_access_redirect_is_failure(self):
        with patch.object(verify.urllib.request, 'build_opener') as opener:
            opener.return_value.open.side_effect = urllib.error.HTTPError(
                'https://listarr.thescudders.org/api/feed?ids=438631', 302, 'Found',
                {'Location': 'https://kylescudder.cloudflareaccess.com/cdn-cgi/access/login/'},
                io.BytesIO(b''))
            self.assertFalse(verify.check_public_app(
                'listarr.thescudders.org', '/api/feed?ids=438631', [{'id': 438631}])['passed'])

    def test_upstream_error_is_failure(self):
        self.assertFalse(self.check('/api/health', b'{"ok":true,"revision":"abc"}', status=502))

    def test_network_error_is_failure(self):
        with patch.object(verify.urllib.request, 'build_opener') as opener:
            opener.return_value.open.side_effect = urllib.error.URLError('offline')
            self.assertFalse(verify.check_public_app(
                'listarr.thescudders.org', '/api/health', None)['passed'])


class AppGateTests(unittest.TestCase):
    def gate(self, path, expected, status, location=''):
        with patch.object(verify.urllib.request, 'build_opener') as opener:
            opener.return_value.open.side_effect = urllib.error.HTTPError(
                'https://listarr.thescudders.org' + path, status, 'Status',
                {'Location': location}, io.BytesIO(b''))
            return verify.check_app_gate('listarr.thescudders.org', path, expected)['passed']

    def test_trackarr_and_postarr_must_be_behind_access(self):
        ingress = json.loads(Path(__file__).with_name('cloudflare').joinpath('ingress.json').read_text())
        for hostname, service in [('trackarr.thescudders.org', 'http://trackarr:3212'),
                                  ('postarr.thescudders.org', 'http://postarr:3228')]:
            # Neither exempt list may name them, so main() demands an Access redirect.
            self.assertNotIn(hostname, verify.APP_GATED)
            self.assertNotIn(hostname, verify.PUBLIC_APPS)
            self.assertIn({'hostname': hostname, 'service': service}, ingress['ingress'])

    def test_sign_in_redirect_passes(self):
        self.assertTrue(self.gate('/', '/auth/sign-in', 302, '/auth/sign-in?redirectTo=%2F'))

    def test_access_redirect_or_open_page_fails(self):
        self.assertFalse(self.gate('/', '/auth/sign-in', 302,
                                   'https://kylescudder.cloudflareaccess.com/cdn-cgi/access/login/x'))
        with patch.object(verify.urllib.request, 'build_opener') as opener:
            opener.return_value.open.return_value = Response(b'<html></html>', 200, 'text/html')
            self.assertFalse(verify.check_app_gate('listarr.thescudders.org', '/', '/auth/sign-in')['passed'])

    def test_api_must_refuse_signed_out_requests(self):
        self.assertTrue(self.gate('/api/search', 401, 401))
        self.assertFalse(self.gate('/api/search', 401, 502))


if __name__ == '__main__':
    unittest.main()
