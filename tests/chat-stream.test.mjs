import assert from 'node:assert/strict';
import test from 'node:test';
import { createSseParser, readChatResponse } from '../src/tutor_qhub_assistant/templates/qhub-assistant/frontend/chat-transport.js';

const final = { answer: 'Końcowa odpowiedź', route: 'answer', citations: [] };
const event = (kind, data) => `event: ${kind}\ndata: ${JSON.stringify(data)}\n\n`;

test('SSE frames survive arbitrary chunk boundaries, CRLF, comments and multiline data', () => {
  const events = [];
  const parse = createSseParser((kind, data) => events.push([kind, data]));
  const body = ': heartbeat\r\nevent: delta\r\ndata: "Zażółć"\r\n\r\nevent: done\r\ndata: {"answer":\r\ndata: "ok"}\r\n\r\n';
  for (const char of body) parse(char);
  assert.deepEqual(events, [['delta', '"Zażółć"'], ['done', '{"answer":\n"ok"}']]);
});

test('deltas reach the UI before done, which supplies the authoritative answer', async () => {
  let controller;
  const stream = new ReadableStream({ start(value) { controller = value; } });
  const encode = text => new TextEncoder().encode(text);
  const shown = [];
  let complete = false;
  const result = readChatResponse(new Response(stream, {headers:{'Content-Type':'text/event-stream'}}), text => shown.push(text)).then(value => {complete = true; return value;});
  const bytes = encode(event('delta', 'Zażółć gęślą'));
  for (const byte of bytes) controller.enqueue(new Uint8Array([byte]));
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(shown, ['Zażółć gęślą']);
  assert.equal(complete, false);
  controller.enqueue(encode(event('done', final)));
  controller.close();
  assert.deepEqual(await result, final);
});

test('EOF without done and malformed delta are failures', async () => {
  for (const body of [event('delta','Partial'), event('delta',{}), 'event: done\ndata: broken\n\n']) {
    await assert.rejects(readChatResponse(new Response(body,{headers:{'Content-Type':'text/event-stream'}}),()=>{}));
  }
});

test('a public stream error is a failure, and old JSON responses still work', async () => {
  await assert.rejects(readChatResponse(new Response(event('error',{code:'stream_interrupted'}),{headers:{'Content-Type':'text/event-stream'}}),()=>{}));
  assert.deepEqual(await readChatResponse(Response.json(final),()=>{}), final);
});
