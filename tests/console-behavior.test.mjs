// Run the shipped inline script against a small DOM and a fully local fetch stub.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { setImmediate as settle } from 'node:timers/promises';
import { runInNewContext } from 'node:vm';

const html = readFileSync(new URL('../deploy/console.html', import.meta.url), 'utf8');
const script = html.match(/<script\b[^>]*>([\s\S]*?)<\/script>/)[1];

function consolePage() {
  const fields = {};
  const buttons = [];
  const requests = [];
  for (const [, tag, attrs] of html.matchAll(/<(\w+)\b([^>]*)>/g)) {
    const id = attrs.match(/\bid="([^"]+)"/)?.[1];
    if (!id && tag !== 'button') continue;
    const element = { id, value: '', textContent: '', hidden: /\bhidden\b/.test(attrs), disabled: false, focus() {} };
    if (tag === 'button') buttons.push(element);
    if (id) fields[id] = element;
  }
  const unlock = buttons.find(button => !button.id);
  runInNewContext(script, {
    document: {
      getElementById: id => fields[id],
      querySelectorAll(selector) {
        if (selector === 'button') return buttons;
        if (selector === 'button:not(#lock)') return buttons.filter(b => b.id !== 'lock');
        throw Error('Unsupported selector ' + selector);
      },
    },
    window: { addEventListener() {} },
    crypto: { randomUUID: () => 'r1' },
    AbortController, AbortSignal, clearTimeout,
    setTimeout: (...args) => setTimeout(...args).unref(),
    fetch(path, options) {
      // Keep the response controllable even after abort to simulate a late completion.
      return new Promise((resolve, reject) => requests.push({
        path, options,
        async respond(body) {
          resolve({ status: 200, ok: true, json: async () => body });
          await settle();
        },
        async disconnect() { reject(Error('offline')); await settle(); },
      }));
    },
  }, { filename: 'deploy/console.html' });

  function next(path) {
    assert.equal(requests.length, 1);
    const req = requests.shift();
    assert.equal(req.path, path);
    return req;
  }
  async function login(token = 'fixture') {
    assert.equal(unlock.disabled, false);
    fields.token.value = token;
    fields.login.onsubmit({ preventDefault() {} });
    const request = next('/health');
    assert.equal(request.options.headers.Authorization, 'Bearer ' + token);
    await request.respond({ mode: 'extractive' });
    assert.equal(fields.desk.hidden, false);
    assert.equal(fields.token.value, '');
  }
  function ask() {
    fields.query.value = 'camellia';
    fields.ask.onclick();
    const request = next('/v1/inbox');
    assert.deepEqual(JSON.parse(request.options.body), { request_id: 'r1', question: 'camellia' });
    return request;
  }
  function lookup() {
    fields.ticket.value = 'r2';
    fields.lookup.onclick();
    return next('/v1/inbox/r2');
  }
  return { fields, login, ask, lookup };
}

const saved = { request_id: 'r1', state: 'ready', answer: 'Friday', citations: ['C1'] };

test('locking aborts the old request and a late result cannot unlock controls in the next session', async () => {
  const { fields, login, ask, lookup } = consolePage();
  await login();
  const first = ask();
  assert.equal(fields.lock.disabled, false);
  fields.lock.onclick();
  assert.equal(first.options.signal.aborted, true);
  assert.equal(fields.login.hidden, false);
  assert.equal(fields.query.value, '');
  assert.equal(fields.ticket.value, '');
  assert.equal(fields.binding.textContent, '');

  await login('second-fixture');
  const second = lookup();
  await first.respond(saved);
  assert.equal(fields.lookup.disabled, true);
  assert.equal(fields.ticket.value, 'r2');
  assert.doesNotMatch(fields.answer.textContent, /Friday/);
  await second.respond({ ...saved, request_id: 'r2', answer: 'Sunday' });
  assert.equal(fields.answer.textContent, 'Sunday');
  assert.match(fields.binding.textContent, /r2/);
  assert.equal(fields.lookup.disabled, false);
});

test('a failed lookup clears the previous answer and citation before the network responds', async () => {
  const { fields, login, ask, lookup } = consolePage();
  await login();
  await ask().respond(saved);
  assert.equal(fields.answer.textContent, 'Friday');
  assert.equal(fields.source.textContent, 'C1');
  assert.match(fields.binding.textContent, /r1/);
  const pending = lookup();
  assert.doesNotMatch(fields.answer.textContent, /Friday/);
  assert.equal(fields.source.textContent, '');
  assert.match(fields.binding.textContent, /r2/);
  await pending.disconnect();
  assert.match(fields.title.textContent, /unavailable/i);
  assert.doesNotMatch(fields.answer.textContent, /Friday/);
  assert.equal(fields.source.textContent, '');
  assert.equal(fields.ticket.value, 'r2');
  assert.equal(fields.lookup.disabled, false);
});

test('both submit and lookup reject a receipt for another request', async () => {
  const { fields, login, ask, lookup } = consolePage();
  await login();
  for (const [start, expected] of [[ask, 'r1'], [lookup, 'r2']]) {
    await start().respond({ ...saved, request_id: 'other-id' });
    assert.match(fields.answer.textContent, /another request/i);
    assert.doesNotMatch(fields.answer.textContent, /Friday/);
    assert.equal(fields.source.textContent, '');
    assert.equal(fields.ticket.value, expected);
    assert.ok(fields.binding.textContent.endsWith(expected));
  }
});
