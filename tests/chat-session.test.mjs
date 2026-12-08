import assert from 'node:assert/strict';
import test from 'node:test';
import { restoreThreads } from '../src/tutor_qhub_assistant/templates/qhub-assistant/frontend/chat-session.js';

const turn = (extra = {}) => ({
  id: 1,
  question: 'Co to jest kubit?',
  unitTitle: 'Wprowadzenie',
  request: { course_key: 'course-a', unit_key: 'unit-a', message: 'Co to jest kubit?' },
  pending: false,
  error: false,
  answer: 'Stan kubitu to $\\alpha|0\\rangle+\\beta|1\\rangle$.',
  citations: [{ course_id: 'course-a', unit_id: 'unit-a' }],
  ...extra,
});
const thread = turns => ({ turns, draft: 'Szkic pytania' });

test('completed answers, source references and a draft survive restoration', () => {
  const saved = { 'course-a': thread([turn()]) };
  assert.deepEqual(restoreThreads(JSON.parse(JSON.stringify(saved))), saved);
});

test('interrupted requests become retryable without changing their original lesson', () => {
  const pending = turn({ pending: true, answer: undefined, citations: undefined });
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
  for (const bad of [null, turn({ id: -1 }), turn({ question: null }), turn({ unitTitle: {} }), turn({ request: {} }), turn({ request: { course_key: 'course-b', unit_key: null, message: 'Inny kurs' } }), turn({ answer: null }), turn({ citations: [null] }), turn({ citations: [{course_id:'course-a',unit_id:'unit-a',unit_title:{}}] })]) {
    assert.deepEqual(restoreThreads({ 'course-a': thread([bad]) }), {});
  }
});
