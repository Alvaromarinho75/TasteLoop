"""Offline blueprint checks. No provider calls or application tests."""
import json
from pathlib import Path
import re
import tomllib

root = Path(__file__).resolve().parents[1]
excluded_dirs = {
    '.git', '.venv', 'artifacts', 'node_modules', '__pycache__',
    '.pytest_cache', '.ruff_cache', '.hypothesis', 'dist',
}
project_files = []
for directory, dirs, filenames in root.walk():
    dirs[:] = [name for name in dirs if name not in excluded_dirs]
    project_files.extend(directory / name for name in filenames)
files = [path for path in project_files if path.suffix == '.md']
for path in files:
    if '.git' in path.parts:
        continue
    text = path.read_text(encoding='utf-8')
    for target in re.findall(r'\]\(([^)]+)\)', text):
        if target.startswith(('https://', 'http://', '#', 'mailto:')):
            continue
        local = (path.parent / target.split('#')[0]).resolve()
        assert local.exists(), f'{path}: missing target {target}'

configs = [path for path in project_files if path.suffix == '.toml']
parsed = {path.relative_to(root).as_posix(): tomllib.loads(path.read_text(encoding='utf-8')) for path in configs}
roles = [value for key, value in parsed.items() if key.startswith('.codex/agents/')]
assert len(roles) == 4
assert {role['name'] for role in roles} == {'researcher', 'builder', 'evaluator', 'reviewer'}
for role in roles:
    assert all(role.get(key) for key in ('name', 'description', 'developer_instructions', 'model', 'model_reasoning_effort'))
    assert not {'sandbox_mode', 'approval_policy', 'mcp_servers'} & role.keys()
    assert role['model'] in ('gpt-6.1-sol', 'gpt-6-luna')
    assert role['model_reasoning_effort'] in ('medium', 'high')
cfg = parsed['.codex/config.toml']
assert cfg['agents']['max_concurrent_threads_per_session'] == 2
assert cfg['mcp_servers']['openaiDeveloperDocs']['url'] == 'https://developers.openai.com/mcp'
runtime = parsed['config/runtime-plan.toml']
assert runtime['max_model_requests'] * runtime['max_input_tokens_per_request'] == runtime['max_total_input_tokens']
assert runtime['max_model_requests'] * runtime['max_output_tokens_per_request'] == runtime['max_total_output_tokens']
assert not runtime['live_enabled_by_default']
assert runtime['additional_budget_brl'] == runtime['project_budget_usd'] == runtime['daily_budget_usd'] == 0
assert runtime['paid_api_requires_explicit_authorization'] is True
assert runtime['offline_conversation_required'] is True
prices = runtime['standard_short_context_usd_per_million']
cost = (6000 * prices['luna_input'] + 1500 * prices['luna_output']) / 1_000_000
assert abs(cost - .00135) < 1e-10

def check_strict(schema):
    if schema.get('type') == 'object':
        assert schema.get('additionalProperties') is False
        assert set(schema.get('required', [])) == set(schema.get('properties', {}))
        for child in schema.get('properties', {}).values():
            check_strict(child)
    if 'items' in schema:
        check_strict(schema['items'])

contracts = list((root / 'contracts').glob('*.json'))
for path in contracts:
    data = json.loads(path.read_text(encoding='utf-8'))
    if data.get('type') == 'function':
        assert data['strict'] is True
        assert 'user_id' not in data['parameters']['properties']
        check_strict(data['parameters'])
    else:
        check_strict(data)

print(f'Blueprint checked: {len(files)} Markdown files, {len(configs)} TOML files, {len(contracts)} JSON contracts.')
print('Checked: local links, role fields, planned token limits, cost arithmetic and strict-object structure.')
print('Not checked: actual Codex loading, provider schema acceptance, API access, product behavior or recommendation quality.')
