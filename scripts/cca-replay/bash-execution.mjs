import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';

export async function executeBash(call, opts) {
  assert.ok(opts['allow-exec'], 'tool execution requires --allow-exec');
  assert.equal(call.name, opts['bash-tool'], 'tool needs a real host adapter');
  const command = call.arguments[opts['command-key'] ?? 'command'];
  assert.equal(typeof command, 'string', 'missing Bash command');
  const execution = await new Promise((resolve, reject) => {
    const child = spawn('/bin/bash', ['--noprofile', '--norc', '-c', command], { cwd: opts.cwd, stdio: ['ignore', 'pipe', 'pipe'], detached: true });
    child.stdout.setEncoding('utf8'); child.stderr.setEncoding('utf8');
    let stdout = '', stderr = '', bytes = 0, timeout, failed = false;
    const stop = (error) => {
      failed = true;
      try { process.kill(-child.pid, 'SIGKILL'); } catch { child.kill('SIGKILL'); }
      reject(error);
    };
    timeout = setTimeout(() => stop(new Error('tool timeout; no result fabricated')), 30000);
    child.on('error', (error) => { clearTimeout(timeout); reject(error); });
    child.stdout.on('data', (chunk) => { bytes += Buffer.byteLength(chunk); stdout += chunk; if (bytes > 4 * 1024 * 1024) stop(new Error('tool output limit exceeded')); });
    child.stderr.on('data', (chunk) => { bytes += Buffer.byteLength(chunk); stderr += chunk; if (bytes > 4 * 1024 * 1024) stop(new Error('tool output limit exceeded')); });
    child.once('close', (code, signal) => {
      clearTimeout(timeout);
      if (!failed) { if (signal) reject(new Error('tool terminated by signal')); else resolve({ stdout, stderr, exitCode: code }); }
    });
  });
  return { execution: { id: call.id, name: call.name, command, ...execution, matched: false },
    result: { role: 'toolResult', toolCallId: call.id, toolName: call.name,
      content: [{ type: 'text', text: execution.stdout + execution.stderr }], isError: execution.exitCode !== 0, timestamp: 0 } };
}
