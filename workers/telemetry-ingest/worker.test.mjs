// node --test workers/telemetry-ingest/worker.test.mjs   (GitHub is faked, nothing leaves the machine)
import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import worker from './worker.js';

const good = {
  schema_version: 1,
  app_version: '7.0.0',
  os_version: 'Windows-11',
  python_version: '3.12.0',
  router_family: 'zte',
  router_model: 'ZTE MC888',
  error_code: '',
  exception_type: 'RuntimeError',
  sanitized_traceback: 'boom',
  capability_summary: { has_5g: true },
  fingerprint: '0123456789abcdef',
};

let calls;
let existing;
beforeEach(() => {
  calls = [];
  existing = [];
  globalThis.fetch = async (url, options) => {
    calls.push({ url: String(url), body: options.body && JSON.parse(options.body) });
    return Response.json(String(url).includes('/search/') ? { items: existing } : { number: 7 });
  };
});

let ip = 0;
function send(body, headers = {}, env = { GITHUB_TOKEN: 'fake' }) {
  return worker.fetch(
    new Request('https://worker.test/report', {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'cf-connecting-ip': `10.0.0.${(ip += 1)}`, ...headers },
      body: typeof body === 'string' ? body : JSON.stringify(body),
    }),
    env,
  );
}

test('a new crash opens one issue, a known one gets a comment', async () => {
  assert.equal((await send(good)).status, 201);
  assert.match(calls[1].url, /\/issues$/);
  existing = [{ number: 3, title: '[auto-triage] zte: RuntimeError [fp:0123456789abcdef]' }];
  assert.equal((await send(good)).status, 200);
  assert.match(calls[3].url, /\/issues\/3\/comments$/);
});

test('text from outside cannot leave the code block', async () => {
  for (const app_version of ['`\n@everyone', '1.0` [x](http://e)', '']) {
    assert.equal((await send({ ...good, app_version })).status, 400, app_version);
  }
  await send({ ...good, sanitized_traceback: '```\n# Heading' });
  assert.equal(calls.at(-1).body.body.split('```').length, 3);
});

test('unknown fields, wrong shapes and large bodies are refused before GitHub is asked', async () => {
  const bad = [
    { ...good, imei: '1' },
    { ...good, capability_summary: { cell_id: 5 } },
    { ...good, fingerprint: 'x' },
    { ...good, os_version: 5 },
    [],
    'not json',
  ];
  for (const body of bad) assert.equal((await send(body)).status, 400);
  assert.equal((await send('x'.repeat(17 * 1024))).status, 413);
  assert.equal((await send(good, { 'content-type': 'text/plain' })).status, 415);
  assert.equal((await send(good, {}, {})).status, 503);
  assert.equal(calls.length, 0);
});

test('one address is limited to ten reports', async () => {
  const from = { 'cf-connecting-ip': '192.0.2.9' };
  for (let i = 0; i < 10; i += 1) assert.equal((await send(good, from)).status, 201);
  const refused = await send(good, from);
  assert.equal(refused.status, 429);
  assert.ok(Number(refused.headers.get('retry-after')) > 0);
});
