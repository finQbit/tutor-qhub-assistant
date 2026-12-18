import assert from 'node:assert/strict';
import test from 'node:test';
import { messagesFor } from '../src/tutor_qhub_assistant/templates/qhub-assistant/frontend/chat-messages.js';
import {
  MAX_MESSAGE_LENGTH, messageLength, restoreThreads, startNewThread,
} from '../src/tutor_qhub_assistant/templates/qhub-assistant/frontend/chat-session.js';

const turn = (extra = {}) => ({
  id: 1,
  question: 'Co to jest kubit?',
  unitTitle: 'Wprowadzenie',
  request: { course_id: 'course-a', unit_id: 'unit-a', message: 'Co to jest kubit?' },
  pending: false,
  error: false,
  answer: 'Stan kubitu to $\\alpha|0\\rangle+\\beta|1\\rangle$.',
  sources: [{ course_id: 'course-a', unit_id: 'unit-a' }, { url: 'https://qiskit.org/' }],
  ...extra,
});
const thread = turns => ({ turns, draft: 'Szkic pytania' });

test('completed answers, sources and a draft survive restoration', () => {
  const saved = { 'course-a': thread([turn()]) };
  assert.deepEqual(restoreThreads(JSON.parse(JSON.stringify(saved))), saved);
});

test('interrupted requests become retryable without changing their original lesson', () => {
  const pending = turn({ pending: true, answer: undefined, sources: undefined });
  const saved = { 'course-a': thread([pending]) };
  const restored = restoreThreads(JSON.parse(JSON.stringify(saved)));
  assert.equal(restored['course-a'].turns[0].pending, false);
  assert.equal(restored['course-a'].turns[0].error, true);
  assert.equal(restored['course-a'].turns[0].interrupted, true);
  assert.deepEqual(restored['course-a'].turns[0].request, pending.request);
  assert.equal(saved['course-a'].turns[0].pending, true);
});

test('a failed request remains retryable after restoration', () => {
  const saved = { 'course-a': thread([turn({ error: true, answer: undefined })]) };
  assert.equal(restoreThreads(saved)['course-a'].turns[0].error, true);
});

test('threads and drafts stay separate for each course', () => {
  const saved = { 'course-a': thread([turn()]), 'course-b': { turns: [], draft: 'Drugi kurs' } };
  assert.deepEqual(restoreThreads(saved), saved);
});

test('invalid storage schemas fall back to an empty conversation', () => {
  for (const saved of [null, [], 'old format', { 'course-a': null }, { 'course-a': { turns: {}, draft: '' } }, { 'course-a': { turns: [], draft: null } }]) {
    assert.deepEqual(restoreThreads(saved), {});
  }
});

test('invalid saved turns cannot crash the conversation or retry another course', () => {
  const proxyRequest = { course_key: 'course-a', unit_key: null, message: 'Co to jest kubit?' };
  for (const bad of [null, turn({ id: -1 }), turn({ question: null }), turn({ unitTitle: {} }), turn({ request: {} }), turn({ request: proxyRequest }), turn({ request: { course_id: 'course-b', unit_id: null, message: 'Inny kurs' } }), turn({ answer: null }), turn({ sources: [null] }), turn({ sources: undefined })]) {
    assert.deepEqual(restoreThreads({ 'course-a': thread([bad]) }), {});
  }
});

test('a message is blocked above 500 characters, counted as the assistant counts them', () => {
  assert.equal(MAX_MESSAGE_LENGTH, 500);
  assert.equal(messageLength(`  ${'a'.repeat(500)}\n`), 500);
  assert.equal(messageLength('😀'.repeat(500)), 500);
  assert.ok(messageLength('a'.repeat(501)) > MAX_MESSAGE_LENGTH);
});

test('a new conversation clears only that course, and only after the server confirmed it', async () => {
  let threads = { 'course-a': thread([turn()]), 'course-b': thread([turn()]) };
  const setThreads = update => { threads = update(threads); };
  const before = threads;

  await assert.rejects(startNewThread('course-a', async () => { throw new Error('503'); }, setThreads));
  assert.equal(threads, before);

  const confirmed = [];
  await startNewThread('course-a', async course => { confirmed.push(course); }, setThreads);
  assert.deepEqual(confirmed, ['course-a']);
  assert.deepEqual(threads['course-a'], { turns: [], draft: 'Szkic pytania' });
  assert.equal(threads['course-b'], before['course-b']);
});

test('strings are Polish when Learning renders in Polish, otherwise English', () => {
  for (const locale of ['pl', 'pl-PL', 'pl_pl']) assert.equal(messagesFor(locale).lang, 'pl');
  for (const locale of ['en', 'en-us', 'de', 'plt', undefined]) assert.equal(messagesFor(locale).lang, 'en');
  const pl = messagesFor('pl');
  const en = messagesFor('en');
  assert.deepEqual(Object.keys(pl), Object.keys(en));
  for (const key of Object.keys(pl)) {
    if (key !== 'lang' && typeof pl[key] === 'string') assert.notEqual(pl[key], en[key], key);
  }
});

test('given saved turns, when restored, then only valid confirmed ratings survive', () => {
  const restore = extra => restoreThreads({ 'course-a': thread([turn(extra)]) });
  const saved = { answerId: 'second', rating: 'down' };
  assert.deepEqual(restore(saved)['course-a'].turns, [turn(saved)]);
  const commented = { ...saved, commented: true };
  assert.deepEqual(restore(commented)['course-a'].turns, [turn(commented)]);
  assert.deepEqual(restore({ ...saved, commented: 'yes' }), {});
  assert.deepEqual(restore({ answerId: 'second', commented: true }), {});
  for (const extra of [{ answerId: 1 }, { rating: 'up' }, { ...saved, rating: 'saving' }]) {
    assert.deepEqual(restore(extra), {});
  }
});
