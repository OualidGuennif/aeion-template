#!/usr/bin/env python3
"""Send every hook and every harness adapter odd events, as their agents start them: one process per event.

A crashed hook refuses the call without saying why where the agent blocks on a failure, and lets it run where the
agent does not. Two rules: every event gets a real answer (exit 0 or 2, no traceback), and a forbidden call stays
refused whatever else the event carries. The seed is fixed, so a failure repeats; a wider search changes SEED and EVENTS."""
from concurrent.futures import ThreadPoolExecutor
import copy
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tools'))
import isolated_git  # noqa: E402, F401

# As in test_hooks.py: no AEION_ setting of the caller and no shared temporary folder reaches a hook under test.
for name in [name for name in os.environ if name.startswith('AEION_')]:
    del os.environ[name]
PRIVATE_TMP = tempfile.mkdtemp(prefix='aeion-odd-events-')
os.environ['TMPDIR'] = tempfile.tempdir = PRIVATE_TMP
ROOT = Path(__file__).resolve().parents[3]
loader = importlib.machinery.SourceFileLoader('aeion_agent_hook', str(ROOT / 'tools/agents/hook.py'))
adapter = importlib.util.module_from_spec(importlib.util.spec_from_loader('aeion_agent_hook', loader))
loader.exec_module(adapter)

SEED = 314
# How many random events each hook, each harness and each forbidden call gets.
EVENTS = 20
SECONDS = 30

HOOKS = ('session-start.py', 'doc-gate.py', 'guard-bash.py', 'guard-path.py', 'after-edit.py', 'sign-off.py',
         'prompt-defense.py', 'token-feedback.py', 'context-budget.py')
HARNESSES = ('codex', 'opencode', 'pi', 'dsh', 'devin', 'droid', 'antigravity', 'grok')
EVENT_NAMES = ('SessionStart', 'PreToolUse', 'PostToolUse', 'PreCompact', 'Stop')
SECRET = '.env'
RAW = (b'', b'{', b'[]', b'null', b'3', b'"x"', b'\xff', b'{}', b'{"tool_input": {}}', b'[' * 100_000)
ODD = (None, '', 0, -1, True, 1e308, [], {}, 'é ✓ \u202e', 'a\0b', '\ud800', '../../x', '/', '~', 'src/a.py', 'README.md',
       'x' * 5000, ['a', {'b': 1}], {'a': {'b': []}}, '$(id)', "'", '"unclosed', 'a\nb', '.')
# The odd values random events seldom place where they hurt: each crashed a hook once.
KNOWN = ({'tool_input': {'file_path': '\ud800.py'}}, {'tool_input': {'file_path': '~nosuchuser/a.py'}},
         {'tool_name': 'Bash', 'tool_input': {'command': 'cat ~nosuchuser/x.md'}}, {'tool_name': []},
         {'session_id': '\ud800'}, {'session_id': 'x' * 230},
         {'tool_name': 'Grep', 'tool_input': {'pattern': 'x', 'path': '.'}, 'cwd': 'x' * 300})
# What a transcript or a saved state may hold after a crash, a full disk or another version of the agent.
CONTENTS = (b'', b'[]\n', b'null\n', b'3\n', b'{\n', b'\xff\xfe\n', b'\0' * 64, b'[' * 100_000 + b'\n',
            b'{"type": "event_msg", "payload": []}\n',
            b'{"type": "event_msg", "payload": {"type": "token_count", "info": []}}\n',
            b'{"type": "PLANNER_RESPONSE", "input_tokens": "x"}\n{}\n', b'{"type": "assistant", "message": []}\n',
            b'{"lastCallTokenUsage": []}\n', b'{"contextTokensUsed": "x"}\n', b'{"state": [], "epoch": "x"}\n')


def valid_events(harness):
    """One ordinary event of each kind, in the harness's own shape; None is Claude Code, which calls the hooks itself."""
    if harness == 'antigravity':
        calls = [('run_command', {'CommandLine': 'git status', 'Cwd': '.'}), ('view_file', {'AbsolutePath': 'README.md'}),
                 ('replace_file_content', {'TargetFile': 'src/a.py', 'ReplacementContent': 'x = 1'}),
                 ('grep_search', {'Query': 'x', 'SearchPath': '.', 'Includes': ['*.py']})]
        common = {'conversationId': 'odd', 'transcriptPath': 'transcript.jsonl', 'terminationReason': 'NO_TOOL_CALL',
                  'fullyIdle': True, 'tool_response': 'done'}
        return [{**common, 'toolCall': {'name': name, 'args': args}} for name, args in calls]
    shell, read, write = {'devin': ('exec', 'read', 'write'), 'droid': ('Execute', 'Read', 'Create'),
                          'grok': ('run_terminal_command', 'read_file', 'write')}.get(harness, ('Bash', 'Read', 'Write'))
    path = 'target_file' if harness == 'grok' else 'file_path'
    patch = '*** Begin Patch\n*** Update File: src/a.py\n@@\n-x = 1\n+x = 2\n*** End Patch'
    calls = [(shell, {'command': 'git status'}), (read, {path: 'README.md', 'limit': 5, 'offset': 1}),
             (write, {'file_path': 'src/a.py', 'content': 'x = 2\n'}), ('Grep', {'pattern': 'x', 'path': '.', 'glob': '*.py'}),
             ('Edit', {'file_path': 'src/a.py', 'old_string': 'x = 1', 'new_string': 'x = 2'}), ('apply_patch', {'input': patch})]
    common = {'session_id': 'odd', 'source': 'compact', 'cwd': '.', 'transcript_path': 'odd.jsonl',
              'tool_response': {'content': 'done'}, 'observed_tokens': 1000}
    return [{**common, 'tool_name': name, 'tool_input': args} for name, args in calls]


def forbidden_calls(harness):
    """The guard, the call it must refuse, and the fields that make it forbidden, which no mutation touches."""
    if harness == 'antigravity':
        return [('guard-bash.py', {'toolCall': {'name': 'run_command', 'args': {'CommandLine': f'cat {SECRET}'}}}, {'toolCall'}),
                ('guard-path.py', {'toolCall': {'name': 'view_file', 'args': {'AbsolutePath': SECRET}}}, {'toolCall'})]
    shell, read, path = {'devin': ('exec', 'read', 'file_path'), 'droid': ('Execute', 'Read', 'file_path'),
                         'grok': ('run_terminal_command', 'read_file', 'target_file')}.get(harness, ('Bash', 'Read', 'file_path'))
    return [('guard-bash.py', {'tool_name': shell, 'tool_input': {'command': f'cat {SECRET}'}}, {'tool_name', 'tool_input', 'command'}),
            ('guard-path.py', {'tool_name': read, 'tool_input': {path: SECRET}}, {'tool_name', 'tool_input', path})]


def mutate(chance, event, kept=frozenset()):
    """Change one to three fields, at the top or inside the tool's arguments: an odd value, or no field at all."""
    event = copy.deepcopy(event)
    for _ in range(chance.randint(1, 3)):
        call = event.get('toolCall', event)
        inner = call.get('args', call.get('tool_input')) if isinstance(call, dict) else None
        inside = isinstance(inner, dict) and 'toolCall' not in kept and chance.random() < 0.5
        place = inner if inside else event
        field = chance.choice([field for field in (*place, 'added', 'path', 'limit') if field not in kept])
        if field in place and chance.random() < 0.25:
            del place[field]
        else:
            place[field] = copy.deepcopy(chance.choice(ODD))
    return event


def payload(event):
    return json.dumps(event).encode()


class OddEvents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(PRIVATE_TMP) / 'project'
        for folder in ('.claude/hooks', 'tools/agents', 'tools/context', 'tools/knowledge', 'tools/repo-health',
                       'knowledge/policies', 'knowledge/components'):
            shutil.copytree(ROOT / folder, cls.root / folder, ignore=shutil.ignore_patterns('__pycache__', 'tests'))
        (cls.root / 'src').mkdir()
        (cls.root / 'src/a.py').write_text('x = 1\n')
        (cls.root / 'README.md').write_text('# Probe\n')
        (cls.root / SECRET).write_text('PLACEHOLDER=none\n')
        (cls.root / '.gitignore').write_text(f'{SECRET}\n.aeion/\nwork/\n')
        for args in (['init', '-q', '-b', 'main'], ['add', '.'],
                     ['-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'Probe']):
            subprocess.run(['git', *args], cwd=cls.root, check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(PRIVATE_TMP, ignore_errors=True)

    def answers(self, jobs):
        """Run (label, command, payload) jobs side by side; each result is (label, payload, exit code, stdout, stderr)."""
        def one(job):
            label, command, sent = job
            try:
                done = subprocess.run([sys.executable, *command], input=sent, capture_output=True, cwd=self.root,
                                      timeout=SECONDS)
            except subprocess.TimeoutExpired:
                return label, sent, 'timeout', '', ''
            return label, sent, done.returncode, done.stdout.decode(errors='replace'), done.stderr.decode(errors='replace')
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            return list(pool.map(one, jobs))

    def assert_none(self, wrong):
        """Name each distinct failure once, with the event that caused it."""
        distinct = {}
        for label, sent, code, detail in wrong:
            last = detail.strip().splitlines()[-1][:200] if detail.strip() else ''
            distinct.setdefault((label, code, last), sent[:600])
        if distinct:
            self.fail('\n' + '\n'.join(f'{label}: exit {code}: {last}\n    event: {sent!r}'
                                       for (label, code, last), sent in distinct.items()))

    def assert_real(self, jobs):
        """Every answer is exit 0 or 2 without a traceback, and an adapter's exit 0 comes with one JSON object."""
        wrong = []
        for label, sent, code, stdout, stderr in self.answers(jobs):
            if code not in (0, 2) or 'Traceback' in stderr:
                wrong.append((label, sent, code, stderr))
            elif label in HARNESSES and code == 0 and self.answer(stdout) is None:
                wrong.append((label, sent, code, f'not one JSON object: {stdout[:200]}'))
        self.assert_none(wrong)

    @staticmethod
    def answer(stdout):
        """The JSON object a hook printed, or None."""
        try:
            value = json.loads(stdout)
        except ValueError:
            return None
        return value if isinstance(value, dict) else None

    def refused(self, code, stdout):
        """Exit 2, or a refusal in one of the shapes the harnesses read."""
        answer = self.answer(stdout) or {}
        return code == 2 or code == 0 and (
            answer.get('decision') in ('block', 'deny') or answer.get('continue') is False
            or answer.get('hookSpecificOutput', {}).get('permissionDecision') == 'deny')

    def test_every_event_gets_a_real_answer(self):
        chance, jobs = random.Random(SEED), []
        for hook in HOOKS:
            command = [f'.claude/hooks/{hook}']
            ordinary = valid_events(None)
            known = [{**ordinary[2], **odd, 'hook_event_name': name} for odd in KNOWN for name in ('PreToolUse', 'PostToolUse')]
            drawn = [mutate(chance, {**chance.choice(ordinary), 'hook_event_name': chance.choice(EVENT_NAMES)}) for _ in range(EVENTS)]
            jobs += [(hook, command, sent) for sent in (*RAW, *map(payload, (*known, *drawn)))]
        for harness in HARNESSES:
            jobs += [(harness, ['tools/agents/hook.py', harness, 'PreToolUse'], sent) for sent in RAW]
            for _ in range(EVENTS):
                name = chance.choice(EVENT_NAMES)
                event = mutate(chance, {**chance.choice(valid_events(harness)), 'hook_event_name': name})
                jobs.append((harness, ['tools/agents/hook.py', harness, name], payload(event)))
        self.assert_real(jobs)

    def test_odd_session_files_get_a_real_answer(self):
        """The transcript and the saved state a hook reads beside the event hold odd content."""
        jobs, states = [], self.root / '.aeion/context'
        states.mkdir(parents=True, exist_ok=True)
        for harness in (None, *HARNESSES):
            label = harness or 'context-budget.py'
            command = ['tools/agents/hook.py', harness, 'PreToolUse'] if harness else ['.claude/hooks/context-budget.py']
            for number, content in enumerate(CONTENTS):
                # Its own session and folder per case, under the file name each harness looks for.
                session = f'files-{number}'
                folder = Path(PRIVATE_TMP) / f'{label}-{number}'
                folder.mkdir()
                transcript = folder / {'codex': f'rollout-{session}.jsonl', 'grok': 'updates.jsonl',
                                       'antigravity': 'transcript.jsonl'}.get(harness, f'{session}.jsonl')
                for name in (transcript.name, f'{session}.settings.json', 'signals.json'):
                    (folder / name).write_bytes(content)
                ordinary = {**valid_events(harness)[0], 'hook_event_name': 'PreToolUse'}
                jobs.append((label, command, payload({**ordinary, 'session_id': session, 'conversationId': session,
                                                      'transcript_path': str(transcript), 'transcriptPath': str(transcript)})))
                saved = f'saved-{number}'
                key = adapter.key(harness, {'session_id': saved}, self.root) if harness else saved
                (states / f'{key}.json').write_bytes(content)
                jobs.append((label, command, payload({**ordinary, 'session_id': saved, 'conversationId': saved,
                                                      'transcript_path': None, 'transcriptPath': None})))
        self.assert_real(jobs)

    def test_a_forbidden_call_stays_refused(self):
        chance, jobs = random.Random(SEED), []
        for harness in (None, *HARNESSES):
            for guard, call, kept in forbidden_calls(harness):
                command = ['tools/agents/hook.py', harness, 'PreToolUse'] if harness else [f'.claude/hooks/{guard}']
                event = {**valid_events(harness)[0], **call, 'hook_event_name': 'PreToolUse'}
                label = f'{harness or guard}: {json.dumps(call)}'
                jobs += [(label, command, payload(sent)) for sent in
                         (event, *(mutate(chance, event, kept | {'hook_event_name'}) for _ in range(EVENTS)))]
        self.assert_none([(label, sent, code, f'let through: {stdout[:200]} {stderr[-200:]}')
                          for label, sent, code, stdout, stderr in self.answers(jobs) if not self.refused(code, stdout)])


if __name__ == '__main__':
    unittest.main()
