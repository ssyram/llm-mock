import assert from 'node:assert/strict';

export function bindingSpec(spec = {}) {
  const rows = Object.entries(spec);
  for (const [name, item] of rows) {
    assert.match(name, /^[A-Z][A-Z0-9_]*$/, 'invalid binding name');
    assert.ok(item && typeof item.recorded === 'string' && item.recorded.length, 'binding needs recorded string');
    assert.ok(typeof item.runtime === 'string' && item.runtime.length, 'binding needs runtime string');
    assert.ok(['exact', 'substring'].includes(item.match), 'binding needs exact/substring match');
    assert.ok(!item.recorded.includes('@@CCA:') && !item.runtime.includes('@@CCA:'), 'reserved binding token');
  }
  for (const field of ['recorded', 'runtime']) for (let i = 0; i < rows.length; i++) {
    for (let j = i + 1; j < rows.length; j++) {
      const a = rows[i][1][field], b = rows[j][1][field];
      assert.ok(!a.includes(b) && !b.includes(a), 'overlapping bindings are ambiguous');
    }
  }
  return spec;
}

function walk(value, convert) {
  if (typeof value === 'string') return convert(value);
  if (Array.isArray(value)) return value.map((item) => walk(item, convert));
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, walk(item, convert)]));
  return value;
}

export function templatize(messages, spec) {
  assert.ok(!JSON.stringify(messages).includes('@@CCA:'), 'source contains reserved binding token');
  const used = new Set();
  const result = walk(messages, (text) => {
    for (const [name, item] of Object.entries(spec)) {
      const found = item.match === 'exact' ? text === item.recorded : text.includes(item.recorded);
      if (found) {
        used.add(name);
        text = item.match === 'exact' ? `@@CCA:${name}@@` : text.split(item.recorded).join(`@@CCA:${name}@@`);
      }
    }
    return text;
  });
  assert.equal(used.size, Object.keys(spec).length, 'unused recorded binding');
  return result;
}

export function materialize(messages, values = {}) {
  for (const [name, value] of Object.entries(values)) {
    assert.match(name, /^[A-Z][A-Z0-9_]*$/, 'invalid runtime binding');
    assert.ok(typeof value === 'string' && value.length && !value.includes('@@CCA:'), 'invalid runtime value');
  }
  const used = new Set();
  const result = walk(messages, (text) => text.replace(/@@CCA:([A-Z][A-Z0-9_]*)@@/g, (_, name) => {
    assert.ok(Object.hasOwn(values, name), 'missing runtime binding');
    used.add(name);
    return values[name];
  }));
  assert.equal(used.size, Object.keys(values).length, 'unused runtime binding');
  return result;
}
