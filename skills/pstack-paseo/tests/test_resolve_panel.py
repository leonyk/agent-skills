import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


RESOLVER = (Path(__file__).resolve().parents[1]
            / 'skills/pstack-paseo/scripts/resolve-panel.py')
ROLE = 'arena runners'


def model(model_id, *efforts):
    return {'id': model_id, 'thinkingOptionIds': list(efforts)}


class PanelResolverTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sheet = self.root / 'sheet.md'
        self.catalog = self.root / 'catalog.json'
        self.calls = self.root / 'calls'
        self.env = {**os.environ, 'PATH': f'{self.root}{os.pathsep}{os.environ["PATH"]}'}
        cli = self.root / 'paseo'
        cli.write_text(f'#!{sys.executable}\n' + '''
import json
from pathlib import Path
import sys

root = Path(__file__).parent
provider = sys.argv[3]
with (root / 'calls').open('a') as calls:
    calls.write(provider + '\\n')
if (root / 'cli-error').exists():
    print((root / 'cli-error').read_text(), file=sys.stderr)
    sys.exit(1)
print(json.dumps(json.loads((root / 'catalog.json').read_text())[provider]))
''')
        cli.chmod(0o755)
        self.catalog.write_text(json.dumps({
            'codex': [model('openai.gpt-6.2-sol', 'high', 'medium'),
                      model('gpt-6.2-sol', 'high'), model('openai.gpt-6.2-astra', 'high'),
                      model('grok-4.6', 'high'), model('unlabeled', 'high'),
                      model('gpt-6-vendor-distill', 'high')],
            'grok': {'models': [model('oci-grok-46', 'high'), model('oci-grok-47', 'high')]},
        }))

    def run_panel(self, sheet, *options, status=0):
        self.sheet.write_text(sheet)
        run = subprocess.run([sys.executable, str(RESOLVER), ROLE, '--sheet',
                              str(self.sheet), *options], env=self.env,
                             capture_output=True, text=True)
        self.assertEqual(status, run.returncode, run.stderr or run.stdout)
        self.assertTrue(run.stdout, run.stderr)
        payload = json.loads(run.stdout)
        self.assertEqual(payload['role'], ROLE)
        return payload

    def test_exact_codex_id_then_catalog_verified_alias(self):
        seats = self.run_panel('arena runners: gpt-6.2-sol, gpt-6.2-astra, gpt-7-missing\n'
                               'default effort: high')['seats']
        self.assertEqual([s.get('launch', {}).get('provider', s.get('error')) for s in seats[:2]],
                         ['codex/gpt-6.2-sol', 'codex/openai.gpt-6.2-astra'])
        self.assertNotIn('launch', seats[2])
        self.assertIn('absent', seats[2]['error'])

    def test_explicit_target_native_alias_and_inherited_family(self):
        seats = self.run_panel('arena runners: grok-4.6, codex/grok-4.6, xai.grok-4.7, '
                               'codex/unlabeled, inherit-parent, codex/gpt-6.2-astra, '
                               'codex/gpt-6-vendor-distill\n'
                               'default effort: high', '--parent', 'codex/openai.gpt-6.2-sol')['seats']
        actual = [(s.get('launch', {}).get('provider', s.get('error')), s.get('family'))
                  for s in seats[:5]]
        self.assertEqual(actual, [('grok/oci-grok-46', 'xai-grok'), ('codex/grok-4.6', 'xai-grok'),
                                  ('grok/oci-grok-47', 'xai-grok'), ('codex/unlabeled', None),
                                  ('codex/openai.gpt-6.2-sol', 'openai-gpt')])
        self.assertIn('absent', seats[5]['error'])
        self.assertNotIn('launch', seats[5])
        self.assertIsNone(seats[6]['family'])

    def test_whitespace_and_repeated_seats_preserve_order_and_effort(self):
        seats = self.run_panel('  arena runners \t :  openai.gpt-6.2-sol @medium, '
                               'openai.gpt-6.2-sol \n default effort : high')['seats']
        self.assertEqual([(s['seat'], s['launch']['settings']['thinkingOptionId']) for s in seats],
                         [(1, 'medium'), (2, 'high')])

    def test_mcp_catalog_is_authoritative_and_accepts_thinking_options(self):
        self.catalog.write_text(json.dumps({'codex': {'provider': 'codex', 'models': [
            {'id': 'gpt-6.2-sol', 'thinkingOptions': [{'id': 'high', 'label': 'High'}]}]}}))
        seats = self.run_panel('arena runners: gpt-6.2-sol, grok-4.7\ndefault effort: high',
                               '--catalog', str(self.catalog))['seats']
        self.assertEqual(seats[0]['launch'], {'provider': 'codex/gpt-6.2-sol',
                                              'settings': {'thinkingOptionId': 'high'}})
        self.assertIn('grok', seats[1]['error'])
        self.assertNotIn('launch', seats[1])
        self.assertFalse(self.calls.exists())

    def test_implicit_oci_grok_does_not_fall_back_to_a_different_route(self):
        self.catalog.write_text(json.dumps({'grok': [model('grok-4.7', 'high')]}))
        seats = self.run_panel('arena runners: grok-4.7, grok/grok-4.7\ndefault effort: high',
                               '--catalog', str(self.catalog))['seats']
        self.assertIn('oci-grok-47', seats[0]['error'])
        self.assertEqual(seats[1]['launch']['provider'], 'grok/grok-4.7')

    def test_absence_accepts_upstream_fallback_but_invalid_rows_do_not(self):
        absent = 'default effort: high\n'
        args = ('--fallback-seat', 'gpt-6.2-astra', '--fallback-seat', 'grok-4.6')
        failure = self.run_panel(absent, status=2)
        self.assertEqual(failure['error']['code'], 'role_absent')
        self.assertEqual(failure['seats'], [])
        fallback = self.run_panel(absent, *args)
        self.assertEqual([s['launch']['provider'] for s in fallback['seats']],
                         ['codex/openai.gpt-6.2-astra', 'grok/oci-grok-46'])
        present = self.run_panel(absent + 'arena runners: grok-4.7', *args)
        self.assertEqual([s['launch']['provider'] for s in present['seats']], ['grok/oci-grok-47'])
        for rows, code in [('arena runners :  ', 'empty_row'),
                           ('arena runners: grok-4.6\n arena runners : grok-4.7', 'duplicate_row')]:
            with self.subTest(rows=rows):
                result = self.run_panel(absent + rows, *args, status=2)
                self.assertEqual(result['error']['code'], code)
                self.assertEqual(result['seats'], [])

    def test_session_effort_is_panel_prerequisite_even_with_an_explicit_seat(self):
        sheet = 'arena runners: openai.gpt-6.2-sol @medium, grok-4.7'
        for args in [(), ('--session-effort', '{"effort":"high"}')]:
            with self.subTest(args=args):
                result = self.run_panel(sheet, *args, status=2)
                self.assertEqual(result['error']['code'], 'session_effort_required')
                self.assertEqual(result['seats'], [])
                self.assertFalse(self.calls.exists())
        seats = self.run_panel(sheet, '--session-effort', 'high')['seats']
        self.assertEqual([s['launch']['settings']['thinkingOptionId'] for s in seats],
                         ['medium', 'high'])

    def test_unsupported_effort_and_invalid_parent_are_seat_errors(self):
        seats = self.run_panel('arena runners: grok-4.7 @ultra, auto @high, grok-4.7 @high',
                               '--parent', 'oci-grok-47')['seats']
        self.assertIn('ultra', seats[0]['error'])
        self.assertIn('high', seats[0]['error'])
        self.assertNotIn('launch', seats[0])
        self.assertEqual(seats[0]['family'], 'xai-grok')
        self.assertIn('provider/model', seats[1]['error'])
        self.assertEqual(seats[2]['launch']['provider'], 'grok/oci-grok-47')

    def test_cli_failure_keeps_structured_root_cause_and_queries_once(self):
        (self.root / 'cli-error').write_text(json.dumps({
            'error': {'code': 'TARGET_AMBIGUOUS',
                      'message': 'Choose --home or --host. access_token=should-never-print',
                      'details': {'token': 'should-never-print'}}}))
        seats = self.run_panel('arena runners: openai.gpt-6.2-sol, openai.gpt-6.2-astra\n'
                               'default effort: high')['seats']
        for seat in seats:
            self.assertIn('TARGET_AMBIGUOUS', seat['error'])
            self.assertIn('Choose --home or --host.', seat['error'])
            self.assertNotIn('should-never-print', seat['error'])
        self.assertEqual(self.calls.read_text().splitlines(), ['codex'])

    def test_malformed_provider_data_preserves_other_provider_results(self):
        sheet = 'arena runners: openai.gpt-6.2-sol, grok-4.7\ndefault effort: high'
        for broken in [None, {'models': {}}, [{'id': 12}], [{'id': 'openai.gpt-6.2-sol'}],
                       [{'id': 'openai.gpt-6.2-sol', 'thinkingOptionIds': 'high'}],
                       [{'id': 'openai.gpt-6.2-sol', 'thinkingOptions': [{}]}]]:
            with self.subTest(broken=broken):
                self.catalog.write_text(json.dumps({
                    'codex': broken, 'grok': [model('oci-grok-47', 'high')]}))
                seats = self.run_panel(sheet)['seats']
                self.assertNotIn('launch', seats[0])
                self.assertIn('catalog', seats[0]['error'])
                self.assertEqual(seats[1]['launch']['provider'], 'grok/oci-grok-47')


if __name__ == '__main__':
    unittest.main()
