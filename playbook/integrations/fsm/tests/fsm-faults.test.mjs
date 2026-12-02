import test from "node:test";
import assert from "node:assert/strict";
import { runFault, FAULTS } from "../oracle/faults.mjs";

test("fault injection: every injected plugin deviation makes the lane fail (detectability proof)", { timeout: 400000 }, () => {
  for (const fault of FAULTS) {
    const result = runFault(fault, null);
    assert.ok(result.detected, `fault ${fault.id} (${fault.class}) survived green — coverage hole: ${result.firstFailure ?? "run passed"}`);
  }
});
