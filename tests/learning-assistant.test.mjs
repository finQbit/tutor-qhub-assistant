import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire, registerHooks } from 'node:module';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const babel = require('@babel/core');
const { renderToStaticMarkup } = require('react-dom/server');
const React = require('react');

// Learning supplies these packages; the test stubs them. AssistantChat only records its props.
const stub = source => ({ url: `data:text/javascript,${encodeURIComponent(source)}`, shortCircuit: true });
const stubs = {
  '@edx/frontend-platform': 'export const getConfig = () => globalThis.qhub.config;',
  '@edx/frontend-platform/auth': 'export const getAuthenticatedUser = () => null; export const fetchAuthenticatedUser = async () => {};',
  '@edx/frontend-platform/i18n': "export const useIntl = () => ({ locale: 'en' });",
  'react-router-dom': "export const useParams = () => ({ courseId: 'course-v1:A+B+C' }); export const useHref = to => to;",
  './AssistantChat': 'export default props => { globalThis.qhub.chat = props; return null; };',
};
registerHooks({
  resolve(specifier, context, nextResolve) {
    if (stubs[specifier]) return stub(stubs[specifier]);
    if (specifier.endsWith('.css')) return stub('');
    if (['./AnswerRating', './AssistantAnswer'].includes(specifier)) return nextResolve(specifier + '.jsx', context);
    const relative = specifier.startsWith('./') && context.parentURL?.endsWith('.jsx');
    return nextResolve(relative && !/\.\w+$/.test(specifier) ? `${specifier}.js` : specifier, context);
  },
  load(url, context, nextLoad) {
    if (!url.endsWith('.jsx')) return nextLoad(url, context);
    const filename = fileURLToPath(url);
    const { code } = babel.transformSync(readFileSync(filename, 'utf8'), {
      filename, babelrc: false, configFile: false, presets: [['@babel/preset-react', { runtime: 'automatic' }]],
    });
    return { format: 'module', source: code, shortCircuit: true };
  },
});
const { default: LearningAssistant } = await import(
  '../src/tutor_qhub_assistant/templates/qhub-assistant/frontend/LearningAssistant.jsx'
);

function render(config) {
  globalThis.qhub = { config };
  return renderToStaticMarkup(React.createElement(LearningAssistant));
}

test('without QHUB_ASSISTANT_URL in the runtime config the panel renders nothing', () => {
  for (const config of [{}, { QHUB_ASSISTANT_URL: '' }]) {
    assert.equal(render(config), '');
    assert.equal(globalThis.qhub.chat, undefined);
  }
});

test('the panel posts to getConfig().QHUB_ASSISTANT_URL read at render', async () => {
  assert.match(render({ QHUB_ASSISTANT_URL: 'https://assistant.example.org/' }), /Assistant/);
  let url;
  const fetch = async target => {
    url = target;
    return new Response('event: done\ndata: {}\n\n', { headers: { 'Content-Type': 'text/event-stream' } });
  };
  await globalThis.qhub.chat.sendMessage({ course_id: 'course-v1:A+B+C', unit_id: null, message: 'Hi' }, { fetch });
  assert.equal(url, 'https://assistant.example.org/chat/stream');
});

const base = '../src/tutor_qhub_assistant/templates/qhub-assistant/frontend/';
async function ratingView(state, rating, locale = 'en', commented) {
  const { RatingView } = await import(base + 'AnswerRating.jsx');
  const { messagesFor } = await import(base + 'chat-messages.js');
  return renderToStaticMarkup(React.createElement(RatingView, { state, rating, commented, m: messagesFor(locale) }));
}

test('given a thumb, when saving, then both buttons wait for confirmation', async () => {
  const { beginSave } = await import(base + 'answer-rating.js');
  const state = beginSave({}, 'second', 'down');
  assert.deepEqual(state.body, { answer_id: 'second', rating: 'down' });
  const html = await ratingView(state);
  assert.equal(html.match(/disabled=/g).length, 2);
  assert.doesNotMatch(html, /aria-pressed="true"|Any comments\?|textarea/);
});

test('given a saved rating, when expanded, then show the exact comment count', async () => {
  const closed = await ratingView({}, 'down');
  assert.match(closed, /Any comments\?/);
  assert.doesNotMatch(closed, /textarea/);
  const html = await ratingView({ comment: '😀'.repeat(500) + ' ' }, 'down');
  assert.match(html, /textarea/);
  assert.match(html, /501\/500/);
  assert.match(html, /disabled=""[^>]*>Send/);
});

test('given a comment, when saving fails, then keep it and restrict retry', async () => {
  const { beginSave, failSave } = await import(base + 'answer-rating.js');
  const state = beginSave({ comment: ' keep ' }, 'second', 'down', true);
  assert.deepEqual(state.body, { answer_id: 'second', rating: 'down', comment: ' keep ' });
  for (const status of [503, 403, 404]) {
    const html = await ratingView(failSave(state, status), 'down');
    assert.match(html, /role="alert"/);
    assert.match(html, /> keep <\/textarea>/);
    assert.equal(html.includes('Try again'), status === 503);
  }
});

for (const [locale, prompt, thanks, label] of [
  ['pl', 'Chcesz coś dodać?', 'Dziękujemy!', 'Źródła'],
  ['en', 'Any comments?', 'Thank you!', 'Sources'],
]) {
  test(`given a rating in ${locale}, when a comment is saved, then thanks replaces the link`, async () => {
    assert.ok((await ratingView({}, 'up', locale)).includes(`>${prompt}</button>`));
    const html = await ratingView({}, 'up', locale, true);
    assert.ok(html.includes(thanks));
    assert.ok(!html.includes(prompt));
  });

  test(`given sources in ${locale}, when rendered, then the list starts collapsed`, async () => {
    const { Sources } = await import(base + 'AssistantChat.jsx');
    const { messagesFor } = await import(base + 'chat-messages.js');
    const html = renderToStaticMarkup(React.createElement(Sources, {
      sources: [{ title: 'Unit' }], m: messagesFor(locale),
    }));
    assert.match(html, new RegExp(`^<details class="qhub-chat__sources"><summary[^>]*>${label}</summary><ul>.*Unit.*</ul></details>$`));
  });
}

const { default: AssistantChat } = await import(base + 'AssistantChat.jsx');
function renderChat(props) {
  return renderToStaticMarkup(React.createElement(AssistantChat, { courseKey: 'Q', ...props }));
}

for (const [locale, label, unitTitle, greeting] of [
  ['pl', 'Asystent', 'Spin', 'Cześć! Pomogę Ci zrozumieć lekcję „Spin”. Zapytaj o pojęcie, przykład albo wyjaśnienie krok po kroku.'],
  ['pl', 'Asystent', null, 'Cześć! Pomogę Ci zrozumieć materiał kursu „Quantum”. Zapytaj o pojęcie, przykład albo wyjaśnienie krok po kroku.'],
  ['en', 'Assistant', 'Spin', 'Hi! I can help you understand the lesson “Spin”. Ask about a concept, an example or a step-by-step explanation.'],
  ['en', 'Assistant', null, 'Hi! I can help you understand the course “Quantum”. Ask about a concept, an example or a step-by-step explanation.'],
]) {
  test(`given an empty ${locale} chat, when opened for a ${unitTitle ? 'lesson' : 'course'}, then only one assistant greets the learner`, () => {
    const html = renderChat({ locale, unitTitle, courseTitle: 'Quantum' });
    const articles = html.match(/<article\b.*?<\/article>/gs) || [];
    assert.equal(articles.length, 1);
    assert.match(articles[0], /class="qhub-chat__message qhub-chat__message--assistant"/);
    assert.ok(articles[0].includes(`</span> ${label}</div>`));
    assert.ok(articles[0].includes(greeting));
    assert.doesNotMatch(html, /qhub-chat__(context|welcome|sources)|qhub-rating|<h3/);
  });
}

test('given no course title, when opened, then the greeting uses the course key', () => {
  assert.match(renderChat({ locale: 'en' }), /understand the course “Q”/);
});

test('given a saved turn, when restored, then the answer replaces the greeting', t => {
  const turn = { id: 1, question: 'Spin?', request: { course_id: 'Q', unit_id: null, message: 'Spin?' }, answer: 'Saved answer', sources: [] };
  const saved = JSON.stringify({ Q: { draft: '', turns: [turn] } });
  Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: { getItem: () => saved } });
  t.after(() => { delete globalThis.sessionStorage; });
  const html = renderChat({ locale: 'en', storageKey: 'chat' });
  assert.match(html, /Saved answer/);
  assert.doesNotMatch(html, /Hi!|Cześć!|qhub-chat__context/);
});
