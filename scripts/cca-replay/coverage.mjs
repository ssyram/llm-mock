import assert from 'node:assert/strict';

export function operationCoverage(manifest, executions) {
  if (!manifest) return { status: 'unverified', reason: 'no parent-provided operation manifest', assertions: [] };
  assert.ok(Array.isArray(manifest.required) && manifest.required.length && manifest.required.every((name) => typeof name === 'string' && name), 'required operation labels needed');
  assert.ok(Array.isArray(manifest.operations), 'operations mapping needed');
  const assertions = manifest.operations.map((entry) => {
    assert.ok(typeof entry.name === 'string' && entry.name && typeof entry.tool === 'string' && entry.tool, 'operation name/tool needed');
    assert.ok(Number.isInteger(entry.call) && entry.call >= 0 && typeof entry.commandIncludes === 'string' && entry.commandIncludes.length, 'explicit call/command binding needed');
    assert.ok(Number.isInteger(entry.expectedExitCode), 'operation needs an explicit expected exit code');
    const execution = executions[entry.call];
    assert.ok(execution, 'operation was not executed');
    assert.equal(execution.name, entry.tool, 'operation tool mismatch');
    assert.ok(execution.command.includes(entry.commandIncludes), 'operation command mismatch');
    assert.equal(execution.matched, true, 'operation result not matched');
    assert.equal(execution.exitCode, entry.expectedExitCode, 'operation exit code mismatch');
    if (entry.outputIncludes !== undefined) {
      assert.ok(typeof entry.outputIncludes === 'string' && entry.outputIncludes.length, 'invalid output assertion');
      assert.ok((execution.stdout + execution.stderr).includes(entry.outputIncludes), 'operation output assertion failed');
    }
    return { name: entry.name, call: entry.call, exitCode: execution.exitCode, matched: true };
  });
  for (const name of manifest.required) assert.ok(assertions.some((entry) => entry.name === name), 'required operation missing');
  return { status: 'passed', required: manifest.required, assertions };
}
