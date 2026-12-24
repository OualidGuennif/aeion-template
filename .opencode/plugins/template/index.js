// Spec: knowledge/operations/agent-compatibility.md
import { spawnSync } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

// A local file tool reads the project's own text; any other result may have come from outside.
const LOCAL = new Set(['Read', 'Grep', 'Glob', 'LS', 'Edit', 'Write', 'MultiEdit', 'NotebookEdit']);
// The hook refuses a payload over 2 MB; a larger result is not forwarded rather than truncated mid-text.
const MAX_RESULT = 256 * 1024;
// The hooks are the ones shipped with this plugin, three folders up, wherever OpenCode starts (a subfolder too): a
// tools/agents/hook.py above the folder a session opens may be planted, and would run as the user.
const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '../../..');

function invoke(event) {
  const result = spawnSync('python3', [resolve(ROOT, 'tools/agents/hook.py'), 'opencode'], {
    cwd: ROOT, input: JSON.stringify(event), encoding: 'utf8', timeout: 15000, maxBuffer: 128 * 1024,
  });
  if (result.error || result.status !== 0) throw new Error('Æion Template hook unavailable; action refused.');
  const output = JSON.parse(result.stdout);
  const reason = output.stopReason || (output.decision === 'block' && output.reason)
    || (output.hookSpecificOutput?.permissionDecision === 'deny' && output.hookSpecificOutput.permissionDecisionReason);
  return { output, reason };
}

function toolEvent(event, name, usage, result) {
  const tool = ({ bash: 'Bash', shell: 'Bash', read: 'Read', grep: 'Grep', edit: 'Edit', write: 'Write' })[event.tool] || event.tool;
  const payload = {
    session_id: event.sessionID, hook_event_name: name,
    tool_use_id: event.id,
    tool_name: tool,
    tool_input: event.input,
    // The last step's tokens feed the shared 450k/500k rule; null until OpenCode reports a step.
    observed_tokens: usage.get(event.sessionID) ?? null,
  };
  // Any result a local file tool did not produce is forwarded; the adapter decides what reads outside.
  if (result !== undefined && !LOCAL.has(tool)) {
    try {
      if (JSON.stringify(result).length <= MAX_RESULT) payload.tool_response = result;
    } catch { /* a result that cannot be serialized carries no text to scan */ }
  }
  return payload;
}

// A step's prompt, cache and answer are the context the next step starts from.
function contextTokens(tokens) {
  const cache = tokens.cache || { read: tokens.cacheRead, write: tokens.cacheWrite };
  return [tokens.input, tokens.output, cache.read, cache.write].reduce((sum, value) => sum + (Number.isInteger(value) ? value : 0), 0);
}

const EVENTS = ['session.step.ended', 'session.compaction.ended', 'session.compaction.failed'];

// OpenCode reports each step's tokens when the step ends; the newest one is the session's context size.
async function measure(ctx, usage, compacting) {
  try {
    for await (const event of ctx.event.subscribe({ types: EVENTS })) {
      const session = event.data?.sessionID;
      if (!session) continue;
      if (event.type === 'session.step.ended') {
        if (event.data.tokens) usage.set(session, contextTokens(event.data.tokens));
        continue;
      }
      // OpenCode swaps in a summary it wrote in the background without calling the compaction hook, so the end of
      // the compaction releases the session too. Its tokens are the summary's cost, not the context size: 0 stands
      // for "compacted, not measured yet".
      compacting.delete(session);
      if (event.type === 'session.compaction.ended') usage.set(session, 0);
    }
  } catch {
    // Without the stream the shared rule keeps the last count, and OpenCode still compacts at its own ceiling.
  }
}

export default {
  id: 'aeion.template',
  async setup(ctx) {
    const usage = new Map();
    const compacting = new Set();
    if (ctx.event?.subscribe) measure(ctx, usage, compacting);
    await ctx.session.hook('prompt', async (event) => {
      const { reason } = invoke({ session_id: event.sessionID, hook_event_name: 'SessionStart', source: 'startup' });
      if (reason) throw new Error(reason);
    });
    await ctx.tool.hook('execute.before', async (event) => {
      const { reason } = invoke(toolEvent(event, 'PreToolUse', usage));
      if (reason) throw new Error(reason);
    });
    await ctx.tool.hook('execute.after', async (event) => {
      if (event.status !== 'completed') return;
      const { reason, output } = invoke(toolEvent(event, 'PostToolUse', usage, event.result));
      // A verified handover past 450k compacts now, not when the model window is nearly full. A session compacted
      // since its last count waits for the next one, or the hook's older count would compact it twice.
      if (output.aeion?.compact && usage.get(event.sessionID) !== 0 && !compacting.has(event.sessionID)) {
        compacting.add(event.sessionID);
        await ctx.session.compact({ sessionID: event.sessionID });
      }
      const message = reason || output.hookSpecificOutput?.additionalContext;
      if (!message) return;
      const content = event.result.content;
      const parts = typeof content === 'string' ? [{ type: 'text', text: content }] : [...(content || [])];
      event.result = { ...event.result, content: [...parts, { type: 'text', text: `Æion Template feedback: ${message}` }] };
    });
    await ctx.session.hook('compaction', async (event) => {
      const { reason, output } = invoke({ session_id: event.sessionID, hook_event_name: 'PreCompact' });
      if (reason) throw new Error(reason);
      compacting.delete(event.sessionID);
      usage.delete(event.sessionID);
      event.system.push({ type: 'text', text: `${output.systemMessage}. Recover from this handover and read AGENTS.md.` });
    });
  },
};
