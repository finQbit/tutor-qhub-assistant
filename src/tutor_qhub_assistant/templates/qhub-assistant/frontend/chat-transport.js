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

function finalResponse(value) {
  if (!value || typeof value.answer !== 'string' || !Array.isArray(value.citations)) throw new Error('Invalid chat response');
  return value;
}

export async function readChatResponse(response, onDelta = () => {}) {
  if (!response.ok) throw new Error(`Assistant returned ${response.status}`);
  if (!response.headers.get('Content-Type')?.toLowerCase().includes('text/event-stream')) {
    return finalResponse(await response.json());
  }
  if (!response.body) throw new Error('Missing stream');
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let result;
  const parse = createSseParser((kind, raw) => {
    if (result) return;
    if (kind === 'delta') {
      const delta = JSON.parse(raw);
      if (typeof delta !== 'string') throw new Error('Invalid delta');
      onDelta(delta);
    } else if (kind === 'done') {
      result = finalResponse(JSON.parse(raw));
    } else if (kind === 'error') {
      throw new Error('Stream interrupted');
    }
  });
  try {
    while (!result) {
      const { value, done } = await reader.read();
      parse(decoder.decode(value, { stream: !done }), done);
      if (done) break;
    }
    if (!result) throw new Error('Stream ended before done');
    return result;
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

export async function sendChat(apiUrl, request, { onDelta, headers = {} } = {}) {
  return readChatResponse(await fetch(apiUrl, {
    method: 'POST', credentials: 'same-origin',
    headers: { ...headers, 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify(request),
  }), onDelta);
}
