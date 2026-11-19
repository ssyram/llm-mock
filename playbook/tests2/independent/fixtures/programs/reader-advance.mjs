import { readFileSync } from "node:fs";

const input = JSON.parse(readFileSync(0, "utf8"));
const amount = Number(input.with.amount);
process.stdout.write(JSON.stringify({
  result: "advanced",
  reader: { ...input.reader, offset: Number(input.reader?.offset ?? 0) + amount }
}));
