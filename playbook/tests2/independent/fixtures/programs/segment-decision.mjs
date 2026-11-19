import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const input = JSON.parse(readFileSync(0, "utf8"));
if (input.with.observationFile) {
  const file = resolve(process.env.PLAYBOOK_TEST_ARTIFACT_DIR, input.with.observationFile);
  writeFileSync(file, JSON.stringify({ mode: input.with.mode }));
}
process.stdout.write(JSON.stringify({
  result: input.with.mode === "skip" ? "skip" : "continue",
  reader: input.reader
}));
