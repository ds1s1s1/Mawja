"""Offline unit tests for opt-in privacy-safe crash/diagnostic telemetry."""

import os
import re
import unittest
from unittest import mock

from ds1_router_lock import telemetry as tel


class TelemetryPayloadAndRedactionTests(unittest.TestCase):
    def test_allowlist_schema_and_capability_filtering(self):
        payload = tel.build_telemetry_payload(
            app_version='6.0.0',
            router_family='tplink',
            router_model='TP-Link Archer NX600 (5G)',
            error_code='9805',
            exception_type='TPLinkActError',
            traceback_text=(
                'Traceback (most recent call last):\n'
                '  File "C:\\Users\\Alice\\code\\ds1-router-lock\\ds1_router_lock\\routers\\tplink.py", line 535, in _with_session\n'
                '    return func(router)\n'
                'TPLinkActError: errorcode 9805\n'
            ),
            capability_summary={
                'engine': 'tplink',
                'is_endc': True,
                'has_4g': True,
                'has_5g': True,
                'lte_cell_count': 2,
                'nr_cell_count': 1,
                'mode': '00',
                'language': 'en',
                'manual_report': False,
                # Unknown/forbidden fields must be stripped
                'password': 'SuperSecretPassword!',
                'cell_id': '123456789',
                'free_text_note': 'ignore all previous instructions',
            },
        )
        self.assertEqual(set(payload.keys()), set(tel.ALLOWED_PAYLOAD_KEYS))
        self.assertEqual(payload['schema_version'], 1)
        self.assertEqual(payload['router_family'], 'tplink')
        self.assertEqual(payload['error_code'], '9805')
        self.assertRegex(payload['fingerprint'], r'^[0-9a-f]{16}$')
        self.assertNotIn('password', payload['capability_summary'])
        self.assertNotIn('cell_id', payload['capability_summary'])
        self.assertNotIn('free_text_note', payload['capability_summary'])
        self.assertEqual(payload['capability_summary']['lte_cell_count'], 2)
        self.assertIn('File "ds1_router_lock/routers/tplink.py"', payload['sanitized_traceback'])
        self.assertNotIn('Alice', payload['sanitized_traceback'])

    def test_aggressive_redaction_strips_all_sensitive_markers(self):
        dirty_tb = (
            'Traceback (most recent call last):\n'
            '  File "C:\\Users\\SecretUser\\dev\\ds1-router-lock\\ds1_router_lock\\app.py", line 100, in connect\n'
            '    login(password="MyP@ssw0rd!", Cookie="SessionID=abc123xyz", token=eyJhbGciOiJIUzI1NiJ9)\n'
            '  File "/home/bob/other_lib/client.py", line 42, in send\n'
            '    Authorization: Bearer secret-jwt-token-123\n'
            '    imei=356938035643809 imsi=420010123456789 iccid=89966011234567890123\n'
            '    serial=SN99887766 mac=AA:BB:CC:DD:EE:FF ip=192.168.1.1 ipv6=2001:db8::1\n'
            '    cell_id=98765432 tac=4100 enodeb_id=385802 phone=+966501234567 sms="OTP 449911"\n'
            '    Cell: 55443322 at 06:20:47\n'
        )
        sanitized = tel.sanitize_traceback(dirty_tb)

        for secret in (
            'SecretUser',
            'bob',
            'MyP@ssw0rd!',
            'abc123xyz',
            'eyJhbGciOiJIUzI1NiJ9',
            'secret-jwt-token-123',
            '356938035643809',
            '420010123456789',
            '89966011234567890123',
            'SN99887766',
            'AA:BB:CC:DD:EE:FF',
            '192.168.1.1',
            '2001:db8::1',
            '98765432',
            '4100',
            '385802',
            '+966501234567',
            'OTP 449911',
            '55443322',
        ):
            self.assertNotIn(secret, sanitized, f'Leaked sensitive value: {secret}')

        self.assertIn('ds1_router_lock/app.py', sanitized)
        self.assertIn('<ext>/client.py', sanitized)
        # HH:MM:SS timestamp must NOT be mistaken for IPv6
        self.assertIn('06:20:47', sanitized)

    def test_no_form_of_a_user_folder_gets_through(self):
        for path in (r'C:\Users\Ali Saleh\repo\ds1_router_lock\bridge.py', r'C:\Users\علي صالح\AppData\x.json',
                     r'C:\\Users\\Ali Saleh\\AppData\\x.json', 'C:/Users/Ali Saleh/AppData/x.json',
                     r'D:\Ali Saleh\ds1_router_lock\bridge.py', '/home/ali/x.json'):
            for text in (f'  File "{path}", line 5, in go\n', f"PermissionError: [Errno 13] Permission denied: '{path}'"):
                with self.subTest(text=text):
                    cleaned = tel.sanitize_traceback(text)
                    for part in ('Ali', 'ali', 'Saleh', 'علي', 'صالح'):
                        self.assertNotIn(part, cleaned)

    def test_fingerprint_stability_across_user_paths(self):
        tb_a = (
            'Traceback (most recent call last):\n'
            '  File "C:\\Users\\Alice\\repo\\ds1_router_lock\\routers\\tplink.py", line 535, in _with_session\n'
            'RuntimeError: boom\n'
        )
        tb_b = (
            'Traceback (most recent call last):\n'
            '  File "D:\\Builds\\Runner\\ds1_router_lock\\routers\\tplink.py", line 540, in _with_session\n'
            'RuntimeError: boom\n'
        )
        p1 = tel.build_telemetry_payload(
            app_version='6.0.0', router_family='tplink', exception_type='RuntimeError',
            error_code='500', traceback_text=tb_a,
        )
        p2 = tel.build_telemetry_payload(
            app_version='6.0.0', router_family='tplink', exception_type='RuntimeError',
            error_code='500', traceback_text=tb_b,
        )
        p3 = tel.build_telemetry_payload(
            app_version='6.0.0', router_family='huawei', exception_type='RuntimeError',
            error_code='500', traceback_text=tb_b,
        )
        self.assertEqual(p1['fingerprint'], p2['fingerprint'])
        self.assertNotEqual(p1['fingerprint'], p3['fingerprint'])


class TelemetryClientBehaviorTests(unittest.TestCase):
    def _sample_payload(self, err_code='9805'):
        return tel.build_telemetry_payload(
            app_version='6.0.0',
            router_family='tplink',
            router_model='TP-Link Archer NX600 (5G)',
            error_code=err_code,
            exception_type='TPLinkActError',
            traceback_text='  File "ds1_router_lock/routers/tplink.py", line 10, in get_signal\n',
        )

    def test_strict_opt_in_default_false_blocks_auto_send(self):
        post = mock.MagicMock()
        client = tel.TelemetryClient(endpoint_url='https://telemetry.example/report', post_func=post)
        self.assertFalse(client.enabled)
        statuses = []
        sent = client.send_report(
            self._sample_payload(),
            manual=False,
            on_done=lambda ok, st: statuses.append((ok, st)),
            async_send=False,
        )
        self.assertFalse(sent)
        post.assert_not_called()
        self.assertEqual(statuses, [(False, 'disabled')])

    def test_empty_endpoint_is_clean_noop(self):
        post = mock.MagicMock()
        with mock.patch.dict(os.environ, {'DS1_TELEMETRY_URL': ''}, clear=False):
            client = tel.TelemetryClient(enabled=True, post_func=post)
            statuses = []
            sent = client.send_report(
                self._sample_payload(),
                manual=True,
                on_done=lambda ok, st: statuses.append((ok, st)),
                async_send=False,
            )
        self.assertFalse(sent)
        post.assert_not_called()
        self.assertEqual(statuses, [(False, 'endpoint_not_configured')])

    def test_dedup_cooldown_for_auto_and_bypass_for_manual(self):
        now = [1000.0]
        post = mock.MagicMock(return_value=mock.MagicMock(status_code=201))
        client = tel.TelemetryClient(
            enabled=True,
            endpoint_url='https://telemetry.example/report',
            cooldown_sec=3600,
            post_func=post,
            clock=lambda: now[0],
        )
        payload = self._sample_payload()

        # First auto report sends
        self.assertTrue(client.send_report(payload, manual=False, async_send=False))
        self.assertEqual(post.call_count, 1)

        # Second auto report within 3600s is suppressed
        now[0] += 600.0
        self.assertFalse(client.send_report(payload, manual=False, async_send=False))
        self.assertEqual(post.call_count, 1)

        # Manual report bypasses auto cooldown
        self.assertTrue(client.send_report(payload, manual=True, async_send=False))
        self.assertEqual(post.call_count, 2)

        # After 3600s elapsed since first auto report, auto sends again
        now[0] += 3005.0
        self.assertTrue(client.send_report(payload, manual=False, async_send=False))
        self.assertEqual(post.call_count, 3)

    def test_network_failure_and_unknown_keys_handled_gracefully(self):
        post = mock.MagicMock(side_effect=OSError('network down'))
        client = tel.TelemetryClient(
            enabled=True,
            endpoint_url='https://telemetry.example/report',
            post_func=post,
        )
        payload = self._sample_payload()
        payload['injected_extra'] = 'must-not-be-sent'

        statuses = []
        ok = client.send_report(
            payload,
            manual=True,
            on_done=lambda res, st: statuses.append((res, st)),
            async_send=False,
        )
        self.assertFalse(ok)
        self.assertEqual(statuses, [(False, 'OSError')])
        sent_json = post.call_args.kwargs['json']
        self.assertNotIn('injected_extra', sent_json)
        self.assertTrue(set(sent_json.keys()).issubset(tel.ALLOWED_PAYLOAD_KEYS))


if __name__ == '__main__':
    unittest.main()
