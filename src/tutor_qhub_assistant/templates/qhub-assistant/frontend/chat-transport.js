/** Incremental SSE framing, independent of fetch chunk boundaries. */
export function createSseParser(onEvent) {
  let buffer = '', kind = 'message', data = [];
  function line(value) {
    if (!value) {
      if (data.length) onEvent(kind, data.join('\n'));
      kind = 'message'; data = [];
    } else if (!value.startsWith(':')) {
      const colon = value.indexOf(':');
      const field = colon < 0 ? value : value.slice(0, colon);
      const content = colon < 0 ? '' : value.slice(colon + 1).replace(/^ /, '');
      if (field === 'event') kind = content;
      if (field === 'data') data.push(content);
    }
  }
  return (text, final = false) => {
    buffer += text;
    const newline = /\r\n|\r|\n/g;
    let match, start = 0;
    while ((match = newline.exec(buffer))) {
      if (match[0] === '\r' && newline.lastIndex === buffer.length && !final) break;
      line(buffer.slice(start, match.index));
      start = newline.lastIndex;
    }
    buffer = buffer.slice(start);
  };
}

const isRecord = value => value !== null && typeof value === 'object' && !Array.isArray(value);

/**
 * Reads `delta` (JSON string) events, then `sources` (JSON array), then `done`.
 * ponytail: the PoC's `done` still carries the final `answer` and `citations`; A2.1 publishes the
 * final schema. A `done` answer replaces the streamed text; a `sources` event wins over `citations`.
 */
export async function readChatResponse(response, onDelta = () => {}) {
  if (!response.headers.get('Content-Type')?.toLowerCase().includes('text/event-stream') || !response.body) {
    throw new Error('Expected an event stream');
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let answerId;
  let answer = '', sources = null, done = false;
  const parse = createSseParser((kind, raw) => {
    if (done || !['delta', 'sources', 'done'].includes(kind)) return;
    const data = JSON.parse(raw);
    if (kind === 'delta') {
      if (typeof data !== 'string') throw new Error('Invalid delta');
      answer += data;
      onDelta(data);
    } else if (kind === 'sources') {
      if (!Array.isArray(data)) throw new Error('Invalid sources');
      sources = data.filter(isRecord);
    } else {
      if (typeof data?.answer === 'string') answer = data.answer;
      if (typeof data?.answer_id === 'string') answerId = data.answer_id;
      sources ??= Array.isArray(data?.citations) ? data.citations.filter(isRecord) : [];
      done = true;
    }
  });
  try {
    while (!done) {
      const { value, done: end } = await reader.read();
      parse(decoder.decode(value, { stream: !end }), end);
      if (end) break;
    }
    if (!done) throw new Error('Stream ended before done');
    return { answer, sources, ...(answerId !== undefined ? { answerId } : {}) };
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

/** POST JSON with the session cookies. On 401: refresh the session token once and retry. */
export async function postToAssistant(assistantUrl, path, body, { refresh, headers = {}, fetch = globalThis.fetch } = {}) {
  const send = () => fetch(assistantUrl.replace(/\/?$/, '/') + path, {
    method: 'POST',
    credentials: 'include',
    headers: { ...headers, 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  let response = await send();
  if (response.status === 401 && refresh) {
    await refresh();
    response = await send();
  }
  if (!response.ok) throw Object.assign(new Error(`Assistant returned ${response.status}`), { status: response.status });
  return response;
}

export async function sendChat(assistantUrl, request, { onDelta, headers, ...options } = {}) {
  const response = await postToAssistant(assistantUrl, 'chat/stream', request, {
    ...options, headers: { ...headers, Accept: 'text/event-stream' },
  });
  return readChatResponse(response, onDelta);
}

/** Resolves only when the assistant confirmed a new conversation for the course. */
export async function startNewConversation(assistantUrl, courseId, options) {
  await postToAssistant(assistantUrl, 'chat/new', { course_id: courseId }, options);
}

function httpUrl(value) {
  if (typeof value !== 'string') return null;
  try {
    const url = new URL(value);
    return ['https:', 'http:'].includes(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
}

/**
 * A cited unit opens in Learning at `<courseUrl>/<course key>/<usage key>`; Learning redirects a
 * unit key to its sequence (CoursewareContainer's checkUnitToSequenceUnitRedirect). Other sources
 * link to their own http(s) `url`.
 */
export function sourceHref(source, courseUrl) {
  const { course_id: course, unit_id: unit } = source;
  if (courseUrl && typeof course === 'string' && typeof unit === 'string'
    && course.startsWith('course-v1:') && unit.startsWith('block-v1:')) {
    return `${courseUrl}/${encodeURIComponent(course)}/${encodeURIComponent(unit)}`;
  }
  return httpUrl(source.url);
}

export async function saveRating(assistantUrl, body, options) {
  const response = await postToAssistant(assistantUrl, 'chat/rating', body, options);
  if (response.status !== 204) throw new Error('Unconfirmed rating');
}
