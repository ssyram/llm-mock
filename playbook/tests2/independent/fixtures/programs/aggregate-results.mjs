import { readFileSync } from "node:fs";

const input = JSON.parse(readFileSync(0, "utf8"));
if (!Array.isArray(input.results) || input.results.length === 0) {
  process.stderr.write("aggregator requires the current batch results");
  process.exit(2);
}
process.stdout.write(JSON.stringify({ result: "complete", reader: input.reader }));
