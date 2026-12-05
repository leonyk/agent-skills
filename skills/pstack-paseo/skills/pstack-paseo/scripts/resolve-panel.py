#!/usr/bin/env python3
"""Resolve pstack panel seats against the current Paseo model catalog."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess


PANEL_ROLES = ('arena runners', 'arena cross-judge pool', 'interrogate reviewers')
ALIASES = ('auto', 'inherit-parent')
GROK_MODELS = {
    name: aliases
    for aliases in (('oci-grok-46', 'grok-4.6', 'xai.grok-4.6'),
                    ('oci-grok-47', 'grok-4.7', 'xai.grok-4.7'))
    for name in aliases
}


class PanelError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def read_settings(path, role, fallback):
    settings = {}
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
    except (OSError, UnicodeError) as error:
        raise PanelError('sheet_unreadable', str(error)) from error
    for line in lines:
        key, separator, value = line.partition(':')
        key = key.strip()
        if separator and key in (role, 'default effort'):
            if key in settings:
                raise PanelError('duplicate_row', f'Duplicate {key} row in {path}.')
            settings[key] = value.strip()
    for key, value in settings.items():
        if not value:
            raise PanelError('empty_row', f'Empty {key} row in {path}.')
    if role in settings:
        entries = settings[role].split(',')
    elif fallback:
        entries = fallback
    else:
        raise PanelError('role_absent', f'Missing {role} row in {path}.')
    return entries, settings.get('default effort', 'session')


def target(model, parent):
    if model in ALIASES:
        if not parent or '/' not in parent:
            raise ValueError(f'{model} requires --parent provider/model from the active Paseo agent.')
        model = parent
    if '/' in model:
        provider, model = model.split('/', 1)
        if not re.fullmatch(r'\w[\w.-]*', provider) or not model:
            raise ValueError('Expected a nonempty provider/model target.')
        return provider, (model,)
    if model in GROK_MODELS:
        return 'grok', (GROK_MODELS[model][0],)
    if model.startswith('openai.'):
        return 'codex', (model,)
    if model.startswith('gpt-'):
        return 'codex', (model, f'openai.{model}')
    raise ValueError(f'No Paseo mapping for {model!r}. Specify an exact provider/model.')


def family(model):
    if model in GROK_MODELS:
        return 'xai-grok'
    if re.fullmatch(r'(?:openai\.)?gpt-(?:4o|\d+(?:\.\d+)?)(?:-(?:astra|sol|terra|luna|mini|nano|codex))?',
                    model):
        return 'openai-gpt'
    return None


def diagnostic(payload):
    message = ''
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            message = next((line.strip() for line in payload.splitlines() if line.strip()), '')
    if isinstance(payload, dict):
        error = payload.get('error')
        if not isinstance(error, dict):
            return ''
        message = ': '.join(v for v in (error.get('code'), error.get('message')) if isinstance(v, str))
    message = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', message)
    message = re.sub(r'(?i)\b(bearer\s+|(?:[\w.-]*(?:token|secret|password|api[-_]?key)|'
                     r'authorization|cookie)\s*[:=]\s*).*',
                     r'\1[redacted]', message)
    message = re.sub(r'(://)[^/\s@]+@', r'\1[redacted]@', message)
    return ' '.join(message.split())[:240]


def catalog(provider, snapshot):
    if snapshot is None:
        result = subprocess.run(['paseo', 'provider', 'models', provider, '--json'],
                                capture_output=True, text=True, errors='replace', timeout=20)
        if result.returncode:
            detail = diagnostic(result.stderr) or diagnostic(result.stdout)
            raise ValueError(f'Paseo catalog for {provider} failed (exit {result.returncode}). {detail}'.rstrip())
        try:
            models = json.loads(result.stdout)
        except ValueError as error:
            raise ValueError(f'Invalid Paseo catalog for {provider}: {error}') from error
    elif provider in snapshot:
        models = snapshot[provider]
    else:
        raise ValueError(f'Provider {provider} is missing from the supplied Paseo catalog.')
    if isinstance(models, dict):
        if 'error' in models:
            raise ValueError(f'Paseo catalog for {provider} failed. {diagnostic(models)}'.rstrip())
        if models.get('provider', provider) != provider:
            raise ValueError(f'Invalid Paseo catalog for {provider}: provider mismatch.')
        models = models.get('models')
    if not isinstance(models, list):
        raise ValueError(f'Invalid Paseo catalog for {provider}: expected a models array.')
    index = {}
    for item in models:
        if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not item['id']:
            raise ValueError(f'Invalid Paseo catalog for {provider}: expected a model id.')
        if item.get('provider', provider) != provider or item['id'] in index:
            raise ValueError(f'Invalid Paseo catalog for {provider}: conflicting model {item["id"]!r}.')
        index[item['id']] = item
    return index


def effort_ids(item, provider_model):
    ids = item.get('thinkingOptionIds')
    if ids is None and isinstance(item.get('thinkingOptions'), list):
        ids = [option.get('id') if isinstance(option, dict) else None for option in item['thinkingOptions']]
    if not isinstance(ids, list) or not all(isinstance(effort, str) and effort for effort in ids):
        raise ValueError(f'Invalid Paseo catalog for {provider_model}: expected thinkingOptionIds '
                         'or thinkingOptions with id fields.')
    return ids


def resolve_panel(entries, default_effort, parent, session_effort, snapshot):
    requested = []
    for entry in entries:
        entry = entry.strip()
        model, separator, effort = entry.partition('@')
        effort = effort.strip() if separator else default_effort
        if effort == 'session':
            if session_effort in ('session', 'null') or not re.fullmatch(r'[\w.-]+', session_effort or ''):
                raise PanelError('session_effort_required', 'Pass the active parent effort as a scalar '
                                 'with --session-effort, or configure an explicit effort before dispatch.')
            effort = session_effort
        requested.append((entry, model.strip(), effort))
    catalogs = {}
    seats = []
    for index, (entry, model, effort) in enumerate(requested, start=1):
        seat = {'seat': index, 'configured': entry, 'family': None}
        seats.append(seat)
        try:
            provider, candidates = target(model, parent)
            if provider not in catalogs:
                try:
                    catalogs[provider] = catalog(provider, snapshot)
                except (ValueError, OSError, subprocess.TimeoutExpired) as error:
                    catalogs[provider] = str(error)
            models = catalogs[provider]
            if isinstance(models, str):
                raise ValueError(models)
            model = next((name for name in candidates if name in models), None)
            if model is None:
                raise ValueError(f'{provider}/{candidates[0]} is absent from the Paseo catalog.')
            provider_model = f'{provider}/{model}'
            seat['family'] = family(model)
            options = effort_ids(models[model], provider_model)
            if effort not in options:
                raise ValueError(f'{provider_model} does not advertise effort {effort!r}. '
                                 f'Available: {", ".join(options) or "none"}.')
            seat['launch'] = {'provider': provider_model, 'settings': {'thinkingOptionId': effort}}
        except ValueError as error:
            seat['error'] = str(error)
    return seats


def main():
    home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('role', choices=PANEL_ROLES)
    parser.add_argument('--sheet', type=Path, default=home / 'pstack-models.md')
    parser.add_argument('--parent', metavar='PROVIDER/MODEL')
    parser.add_argument('--session-effort', metavar='LEVEL')
    parser.add_argument('--catalog', type=Path, help='JSON map from provider to its current Paseo models')
    parser.add_argument('--fallback-seat', action='append', metavar='MODEL[@EFFORT]',
                        help='upstream seat to validate when the role row is absent (repeatable)')
    args = parser.parse_args()
    try:
        entries, default_effort = read_settings(args.sheet, args.role, args.fallback_seat)
        snapshot = None
        if args.catalog is not None:
            try:
                snapshot = json.loads(args.catalog.read_text(encoding='utf-8'))
            except (OSError, ValueError) as error:
                raise PanelError('invalid_catalog', f'Could not read the Paseo catalog: {error}') from error
            if not isinstance(snapshot, dict):
                raise PanelError('invalid_catalog', 'Expected a JSON map from provider to its Paseo models.')
        seats = resolve_panel(entries, default_effort, args.parent, args.session_effort, snapshot)
    except PanelError as error:
        print(json.dumps({'role': args.role, 'seats': [], 'error': {'code': error.code, 'message': str(error)}},
                         indent=2))
        return 2
    print(json.dumps({'role': args.role, 'seats': seats}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
