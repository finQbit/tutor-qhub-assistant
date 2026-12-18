import assert from 'node:assert/strict';
import test from 'node:test';
import {
  createSseParser, readChatResponse, saveRating, sendChat, sourceHref, startNewConversation,
} from '../src/tutor_qhub_assistant/templates/qhub-assistant/frontend/chat-transport.js';

const event = (kind, data) => `event: ${kind}\ndata: ${JSON.stringify(data)}\n\n`;
const stream = body => new Response(body, { headers: { 'Content-Type': 'text/event-stream' } });
const unit = { course_id: 'course-v1:finQbit+QP001-EN+main', unit_id: 'block-v1:finQbit+QP001-EN+main+type@vertical+block@l01', unit_title: 'Lekcja' };

test('SSE frames survive arbitrary chunk boundaries, CRLF, comments and multiline data', () => {
  const events = [];
  const parse = createSseParser((kind, data) => events.push([kind, data]));
  const body = ': heartbeat\r\nevent: delta\r\ndata: "Zażółć"\r\n\r\nevent: done\r\ndata: {"answer":\r\ndata: "ok"}\r\n\r\n';
  for (const char of body) parse(char);
  assert.deepEqual(events, [['delta', '"Zażółć"'], ['done', '{"answer":\n"ok"}']]);
});

test('deltas reach the UI before sources and done complete the answer', async () => {
  let controller;
  const body = new ReadableStream({ start(value) { controller = value; } });
  const encode = text => new TextEncoder().encode(text);
  const shown = [];
  let complete = false;
  const result = readChatResponse(stream(body), text => shown.push(text)).then(value => { complete = true; return value; });
  for (const byte of encode(event('delta', 'Zażółć gęślą'))) controller.enqueue(new Uint8Array([byte]));
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(shown, ['Zażółć gęślą']);
  assert.equal(complete, false);
  controller.enqueue(encode(event('delta', ' jaźń') + event('sources', [unit]) + event('done', {})));
  controller.close();
  assert.deepEqual(await result, { answer: 'Zażółć gęślą jaźń', sources: [unit] });
});

test("the PoC's done supplies the final answer and its citations as sources", async () => {
  const done = { answer: 'Końcowa odpowiedź', route: 'answer', citations: [{ course_id: 'qp001-en', unit_id: 'm1_l01', unit_title: 'L1' }] };
  assert.deepEqual(await readChatResponse(stream(event('delta', 'Wstęp') + event('done', done))), { answer: done.answer, sources: done.citations });
});

test('EOF without done, a malformed event and a JSON body are failures', async () => {
  for (const body of [event('delta', 'Partial'), event('delta', {}), event('sources', {}), 'event: done\ndata: broken\n\n']) {
    await assert.rejects(readChatResponse(stream(body)));
  }
  await assert.rejects(readChatResponse(Response.json({ answer: 'ok', citations: [] })));
});

function fakeFetch(...statuses) {
  const calls = [];
  const fetch = async (url, init) => {
    calls.push({ url, init });
    const status = statuses.shift();
    return status === 200 ? stream(event('done', { answer: 'ok' })) : new Response(null, { status });
  };
  return { fetch, calls };
}

test('the panel posts JSON with credentials to <assistant URL>chat/stream', async () => {
  const { fetch, calls } = fakeFetch(200);
  const request = { course_id: unit.course_id, unit_id: null, message: 'Hej' };
  assert.deepEqual(await sendChat('https://assistant.example/', request, { fetch }), { answer: 'ok', sources: [] });
  assert.equal(calls[0].url, 'https://assistant.example/chat/stream');
  assert.equal(calls[0].init.credentials, 'include');
  assert.equal(calls[0].init.headers['Content-Type'], 'application/json');
  assert.deepEqual(JSON.parse(calls[0].init.body), request);
});

test('401 refreshes the session token once and retries once', async () => {
  let refreshed = 0;
  const refresh = async () => { refreshed += 1; };
  const ok = fakeFetch(401, 200);
  assert.equal((await sendChat('https://a.example/', unit, { fetch: ok.fetch, refresh })).answer, 'ok');
  assert.deepEqual([ok.calls.length, refreshed], [2, 1]);

  const expired = fakeFetch(401, 401);
  await assert.rejects(sendChat('https://a.example/', unit, { fetch: expired.fetch, refresh }), { status: 401 });
  assert.deepEqual([expired.calls.length, refreshed], [2, 2]);
});

test('403 is an error without refresh or retry', async () => {
  let refreshed = 0;
  const { fetch, calls } = fakeFetch(403);
  await assert.rejects(sendChat('https://a.example/', unit, { fetch, refresh: async () => { refreshed += 1; } }), { status: 403 });
  assert.deepEqual([calls.length, refreshed], [1, 0]);
});

test('a new conversation resolves only when the assistant confirms it', async () => {
  const ok = fakeFetch(204);
  await startNewConversation('https://a.example', unit.course_id, { fetch: ok.fetch });
  assert.equal(ok.calls[0].url, 'https://a.example/chat/new');
  assert.deepEqual(JSON.parse(ok.calls[0].init.body), { course_id: unit.course_id });
  await assert.rejects(startNewConversation('https://a.example/', unit.course_id, { fetch: fakeFetch(503).fetch }));
});

test('a cited unit links to Learning; other sources only to their own http(s) URL', () => {
  assert.equal(sourceHref(unit, '/learning/course'),
    '/learning/course/course-v1%3AfinQbit%2BQP001-EN%2Bmain/block-v1%3AfinQbit%2BQP001-EN%2Bmain%2Btype%40vertical%2Bblock%40l01');
  assert.equal(decodeURIComponent(sourceHref(unit, '/learning/course').split('/').at(-1)), unit.unit_id);
  assert.equal(sourceHref({ course_id: 'qp001-en', unit_id: 'm1_l01' }, '/learning/course'), null);
  assert.equal(sourceHref(unit, null), null);
  assert.equal(sourceHref({ url: 'https://qiskit.org/' }, '/learning/course'), 'https://qiskit.org/');
  assert.equal(sourceHref({ url: 'javascript:alert(1)' }, '/learning/course'), null);
});

test('given done, when read, then only string answer ids survive', async () => {
  for (const id of ['second', 42, null]) {
    const result = await readChatResponse(stream(event('done', { answer_id: id })));
    assert.equal(result.answerId, typeof id === 'string' ? id : undefined);
  }
});

test('given two answers, when rating the second twice, then post once per save', async () => {
  const calls = [];
  const fetch = async (url, options) => {
    calls.push([url, JSON.parse(options.body)]);
    return new Response(null, { status: 204 });
  };
  const { beginSave } = await import('../src/tutor_qhub_assistant/templates/qhub-assistant/frontend/answer-rating.js');
  const answers = await Promise.all(['first', 'second'].map(answer_id =>
    readChatResponse(stream(event('done', { answer_id })))));
  const { answerId } = answers[1];
  for (const state of [beginSave({}, answerId, 'down'), beginSave({ comment: ' ok ' }, answerId, 'down', true)]) {
    await saveRating('/api/', state.body, { fetch });
  }
  assert.deepEqual(calls, [
    ['/api/chat/rating', { answer_id: 'second', rating: 'down' }],
    ['/api/chat/rating', { answer_id: 'second', rating: 'down', comment: ' ok ' }],
  ]);
});
