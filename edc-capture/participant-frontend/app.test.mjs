import assert from "node:assert/strict";
import test from "node:test";

import { title } from "./app.mjs";

test("title", () => {
  assert.equal(title(), "capture");
});
