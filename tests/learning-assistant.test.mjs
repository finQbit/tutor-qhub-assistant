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
