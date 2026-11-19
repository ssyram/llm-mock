import { readFileSync } from "node:fs";

const input = JSON.parse(readFileSync(0, "utf8"));
process.stdout.write(String(input.message).includes("explicit-compaction-marker") ? "pass" : "fail");
