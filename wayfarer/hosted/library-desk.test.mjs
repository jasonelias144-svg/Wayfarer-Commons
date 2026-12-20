import assert from "node:assert/strict";
import test from "node:test";
import {libraryDesk} from "./library-desk.mjs";

test("a room uses the hosted reader contract through its own admitted transport", async () => {
  const calls = [];
  const desk = libraryDesk("https://commons.example", async (url, options) => {
    const body = options.body && JSON.parse(options.body);
    calls.push([url.origin, url.pathname, options.method, options.redirect, body]);
    return Response.json({ok: true});
  });
  await desk.locate();
  await desk.ask("How do residents compose together?", 2);
  await desk.read("history/example", 10, 5);
  assert.deepEqual(calls, [
    ["https://commons.example", "/api/library/location", "GET", "error", undefined],
    ["https://commons.example", "/api/library/ask", "POST", "error", {question: "How do residents compose together?", limit: 2}],
    ["https://commons.example", "/api/library/passage", "POST", "error", {source: "history/example", line: 10, column: 5}],
  ]);
  const denied = libraryDesk("https://commons.example", async () => new Response(null, {status: 403}));
  await assert.rejects(() => denied.locate(), /403/);
});
