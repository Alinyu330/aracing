import test from "node:test";
import assert from "node:assert/strict";
import { parseRange, default as worker } from "../worker.js";

const BODY = new TextEncoder().encode("hello world");

function makeObject(start = 0, end = BODY.length) {
  return {
    body: new Blob([BODY.subarray(start, end)]).stream(),
    size: BODY.length,
    httpEtag: '"etag-test"',
    uploaded: new Date("2026-11-28T00:00:00Z"),
    httpMetadata: { contentType: "application/octet-stream" },
  };
}

function makeEnv() {
  return {
    RELEASES: {
      async head() {
        return { size: BODY.length, httpEtag: '"etag-test"', uploaded: new Date("2026-11-28T00:00:00Z") };
      },
      async get(_key, options) {
        if (options?.range) {
          const { offset, length } = options.range;
          return makeObject(offset, offset + length);
        }
        return makeObject();
      },
    },
    ASSETS: {
      async fetch() {
        return new Response("static index", { status: 200 });
      },
    },
  };
}

test("parseRange handles common forms", () => {
  assert.deepEqual(parseRange("bytes=0-4", 11), { offset: 0, length: 5, start: 0, end: 4 });
  assert.deepEqual(parseRange("bytes=6-", 11), { offset: 6, length: 5, start: 6, end: 10 });
  assert.deepEqual(parseRange("bytes=-5", 11), { offset: 6, length: 5, start: 6, end: 10 });
  assert.equal(parseRange("bytes=20-30", 11), "invalid");
  assert.equal(parseRange("bytes=5-2", 11), "invalid");
  assert.equal(parseRange("", 11), null);
});

test("download returns attachment headers and body", async () => {
  const response = await worker.fetch(new Request("https://example.com/download/setup"), makeEnv());
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-length"), String(BODY.length));
  assert.match(response.headers.get("content-disposition"), /ARacing-0.5.0-win64-setup\.exe/);
  assert.equal(response.headers.get("accept-ranges"), "bytes");
  assert.match(response.headers.get("cache-control"), /immutable/);
  assert.equal(await response.text(), "hello world");
});

test("HEAD returns metadata without body", async () => {
  const response = await worker.fetch(
    new Request("https://example.com/download/portable", { method: "HEAD" }),
    makeEnv(),
  );
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-length"), String(BODY.length));
  assert.equal(await response.text(), "");
});

test("range requests return 206 with content-range", async () => {
  const response = await worker.fetch(
    new Request("https://example.com/download/setup", { headers: { Range: "bytes=0-4" } }),
    makeEnv(),
  );
  assert.equal(response.status, 206);
  assert.equal(response.headers.get("content-range"), "bytes 0-4/11");
  assert.equal(response.headers.get("content-length"), "5");
  assert.equal(await response.text(), "hello");
});

test("invalid range returns 416", async () => {
  const response = await worker.fetch(
    new Request("https://example.com/download/setup", { headers: { Range: "bytes=50-60" } }),
    makeEnv(),
  );
  assert.equal(response.status, 416);
  assert.equal(response.headers.get("content-range"), "bytes */11");
});

test("unknown file returns 404", async () => {
  const response = await worker.fetch(new Request("https://example.com/download/nope"), makeEnv());
  assert.equal(response.status, 404);
});

test("health and static assets", async () => {
  const health = await worker.fetch(new Request("https://example.com/health"), makeEnv());
  assert.equal(health.status, 200);
  assert.equal((await health.json()).version, "0.5.0");
  const page = await worker.fetch(new Request("https://example.com/"), makeEnv());
  assert.equal(await page.text(), "static index");
});
