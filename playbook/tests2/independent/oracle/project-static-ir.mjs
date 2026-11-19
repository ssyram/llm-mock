import { dirname, relative } from "node:path";

const PROGRAMS = new Set(["segment", "aggregator"]);
const MATCHERS = new Set(["user", "toolResult", "matchSystem", "matchCompaction"]);
const REF = /\{\{ (params|vars)\.([A-Za-z0-9_]+) \}\}/g;
const WHOLE_REF = /^\{\{ (params|vars)\.([A-Za-z0-9_]+) \}\}$/;

export function projectStaticIr(ir) {
  if (ir?.schemaVersion !== 1 || !Array.isArray(ir.units) || typeof ir.root !== "string") {
    throw new Error("compile observations must return generic ir schemaVersion=1/root/units");
  }
  const base = dirname(ir.root);
  const units = ir.units.map((unit) => projectUnit(unit, unit.path === ir.root ? "<root>" : relative(base, unit.path))).sort((a, b) => a.id.localeCompare(b.id));
  return { schemaVersion: 1, unitIds: units.map((unit) => unit.id), units };
}

export function rootStaticUnit(projected) {
  const root = projected.units.find((unit) => unit.id === "<root>");
  if (!root) throw new Error("projected IR has no <root> unit");
  return root;
}

function projectUnit(unit, id) {
  return {
    id,
    front: structuredClone(unit.front),
    blockKinds: unit.blocks.map((block) => block.kind),
    groups: unit.groups.map(projectGroup),
    responseSummary: unit.groups.map((group) => ({
      sayPresent: group.say !== null,
      say: group.say?.text ?? "",
      callTools: group.slots.map((slot) => slot.call.tool),
      callParams: group.slots.map((slot) => structuredClone(slot.call.params)),
      resultModes: group.slots.map((slot) => slot.toolResult ? "explicit" : "default"),
      affineHolderCount: group.slots.filter((slot) => slot.toolResult?.cases.some((item) => item.pass)).length,
      aggregatorKind: group.aggregation?.kind ?? null
    })),
    labels: Object.entries(unit.labels).map(([name, entry]) => ({ name, index: entry.index, position: entry.position, groupIdx: entry.groupIdx })).sort((a, b) => a.name.localeCompare(b.name)),
    imports: unit.blocks.filter((block) => block.kind === "import").map((block) => ({ index: block.index, path: block.path, with: structuredClone(block.with) })),
    gotos: unit.blocks.filter((block) => block.kind === "goto").map((block) => ({ index: block.index, to: block.to })),
    programs: unit.blocks.filter((block) => PROGRAMS.has(block.kind)).map(projectProgram),
    matchers: unit.blocks.filter((block) => MATCHERS.has(block.kind)).map((block) => ({ index: block.index, kind: block.kind, cases: projectCases(block.cases) })),
    refs: collectRefs(unit.blocks)
  };
}

function projectGroup(group) {
  const calls = group.slots.map((slot) => ({
    index: slot.call.index,
    tool: slot.call.tool,
    params: structuredClone(slot.call.params),
    expect: slot.expect ? { index: slot.expect.index, exitCode: slot.expect.exitCode, contains: slot.expect.contains } : null,
    result: slot.toolResult
      ? { mode: "explicit", index: slot.toolResult.index, cases: projectCases(slot.toolResult.cases) }
      : { mode: "default", cases: [{ matcher: "otherwise", value: true, pass: null }] }
  }));
  return {
    say: group.say === null ? null : group.say.text,
    calls,
    aggregation: group.aggregation ? projectProgram(group.aggregation) : null,
    first: group.first,
    last: group.last,
    affineToHolderIndexes: calls.filter((call) => call.result.cases.some((item) => item.pass !== null)).map((call) => call.result.index)
  };
}

function projectProgram(block) {
  return {
    index: block.index,
    kind: block.kind,
    command: block.command,
    with: structuredClone(block.with),
    save: structuredClone(block.save),
    volatile: block.volatile,
    cases: projectCases(block.cases)
  };
}

function projectCases(cases = []) {
  return cases.map((item) => ({ matcher: item.matcher, value: structuredClone(item.value), pass: item.pass?.to ?? null }));
}

function collectRefs(blocks) {
  const refs = [];
  for (const block of blocks) {
    if (block.kind === "say") scan(block.text, block.index, "text", refs);
    if (block.kind === "call") scan(block.params, block.index, "params", refs);
    if (block.kind === "import") scan(block.with, block.index, "with", refs);
    if (PROGRAMS.has(block.kind)) scan(block.with, block.index, "with", refs);
  }
  return refs.sort((a, b) => a.blockIndex - b.blockIndex || a.valuePath.localeCompare(b.valuePath) || a.name.localeCompare(b.name));
}

function scan(value, blockIndex, valuePath, refs) {
  if (typeof value === "string") {
    const whole = WHOLE_REF.exec(value);
    for (const match of value.matchAll(REF)) refs.push({ blockIndex, valuePath, scope: match[1], name: match[2], wholeValue: Boolean(whole) });
    return;
  }
  if (Array.isArray(value)) return value.forEach((item, index) => scan(item, blockIndex, `${valuePath}[${index}]`, refs));
  if (value && typeof value === "object") {
    for (const [key, item] of Object.entries(value)) scan(item, blockIndex, `${valuePath}.${key}`, refs);
  }
}
