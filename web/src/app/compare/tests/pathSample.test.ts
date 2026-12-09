// Run: npm run test:compare
import assert from "node:assert/strict";
import { test } from "node:test";
import { sampleEvents } from "../pathSample";

test("sample uses only recorded event quarters and matches full-sample shares to within one line", () => {
  const counts = [432, 378, 350, 321, 293, 229, 217, 214, 204, 165, 177, 131];   // AA2-119 COD histogram, 10,000 paths
  const ev = sampleEvents(counts, 10000, 100);
  assert.equal(ev.length, 100);
  assert.ok(ev.every((q) => q === null || (Number.isInteger(q) && q >= 1 && q <= 12 && counts[q - 1] > 0)));
  const reached = ev.filter((q) => q !== null).length;
  assert.ok(Math.abs(reached - 31.11) <= 1);
  let cum = 0;
  counts.forEach((c, k) => {
    cum += c;
    const drawn = ev.filter((q) => q !== null && q <= k + 1).length;
    assert.ok(Math.abs(drawn - cum / 100) <= 1, `quarter ${k + 1}`);
  });
});

test("sample is deterministic and handles no events", () => {
  assert.deepEqual(sampleEvents([5, 5], 100, 10), sampleEvents([5, 5], 100, 10));
  assert.ok(sampleEvents([0, 0, 0], 1000, 50).every((q) => q === null));
});
