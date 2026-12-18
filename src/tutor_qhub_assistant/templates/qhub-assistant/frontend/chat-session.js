/** Tab-local UI state. Browser storage may be unavailable or full. */
export function readSession(key) {
  if (!key) return null;
  try {
    return JSON.parse(sessionStorage.getItem(key));
  } catch {
    return null;
  }
}

export function saveSession(key, value) {
  if (!key) return;
  try {
    sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Keep the conversation usable in memory if persistence is unavailable.
  }
}

const isRecord = value => value !== null && typeof value === 'object' && !Array.isArray(value);

function isSavedTurn(turn, courseKey) {
  if (!isRecord(turn) || !Number.isSafeInteger(turn.id) || turn.id < 1
    || typeof turn.question !== 'string' || !isRecord(turn.request)
    || (turn.unitTitle != null && typeof turn.unitTitle !== 'string')) return false;
  const request = turn.request;
  if (request.course_id !== courseKey || request.message !== turn.question
    || !(request.unit_id === null || typeof request.unit_id === 'string')) return false;
  if ('answerId' in turn && typeof turn.answerId !== 'string') return false;
  if ('rating' in turn && (!('answerId' in turn) || !['up', 'down'].includes(turn.rating))) return false;
  if ('commented' in turn && (!turn.rating || typeof turn.commented !== 'boolean')) return false;
  if (turn.pending || turn.error) return true;
  return typeof turn.answer === 'string' && Array.isArray(turn.sources) && turn.sources.every(isRecord);
}

/** An interrupted browser request cannot resume; keep it available for explicit retry. */
export function restoreThreads(value) {
  if (!isRecord(value)) return {};
  const entries = Object.entries(value);
  if (entries.some(([key, thread]) => !isRecord(thread) || typeof thread.draft !== 'string'
    || !Array.isArray(thread.turns) || !thread.turns.every(turn => isSavedTurn(turn, key)))) return {};
  return Object.fromEntries(entries.map(([key, thread]) => [key, {
    draft: thread.draft,
    turns: thread.turns.map(turn => ({
      ...turn,
      pending: false,
      error: Boolean(turn.error || turn.pending),
      ...(turn.pending ? { interrupted: true } : {}),
    })),
  }]));
}

export const MAX_MESSAGE_LENGTH = 500;

/** Code points, as the assistant counts them (Python `len`), not UTF-16 units. */
export const messageLength = text => [...text.trim()].length;

/** The server's conversation changes first; this course's cached turns go only after it confirmed. */
export async function startNewThread(courseKey, startNew, setThreads) {
  await startNew(courseKey);
  setThreads(threads => ({ ...threads, [courseKey]: { draft: threads[courseKey]?.draft || '', turns: [] } }));
}
