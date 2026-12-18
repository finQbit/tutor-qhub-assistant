import AnswerRating from './AnswerRating';
import React, { useEffect, useId, useRef, useState } from 'react';
import AssistantAnswer from './AssistantAnswer';
import { messagesFor } from './chat-messages';
import { MAX_MESSAGE_LENGTH, messageLength, readSession, restoreThreads, saveSession, startNewThread } from './chat-session';
import { sourceHref } from './chat-transport';
import './assistant.css';

const emptyThread = () => ({ turns: [], draft: '' });
const text = value => (typeof value === 'string' && value ? value : null);

export function Sources({ sources, courseKey, courseUrl, m }) {
  if (!sources?.length) return null;
  const key = source => `${source.course_id}|${source.unit_id}|${source.url}`;
  const unique = sources.filter((source, index) => sources.findIndex(item => key(item) === key(source)) === index);
  const items = unique.map(source => {
    const href = sourceHref(source, courseUrl);
    const otherCourse = source.course_id !== courseKey && text(source.course_title);
    const label = <><span>{text(source.unit_title) || text(source.title) || text(source.unit_id) || href}</span>{otherCourse && <small>{otherCourse}</small>}</>;
    return (
      <li key={key(source)}>
        {href ? <a href={href} target="_blank" rel="noopener noreferrer">{label}</a> : <div>{label}</div>}
      </li>
    );
  });
  return (
    <details className="qhub-chat__sources">
      <summary className="qhub-chat__sources-label">{m.sources}</summary>
      <ul>{items.slice(0, 3)}</ul>
      {items.length > 3 && (
        <details className="qhub-chat__sources-more">
          <summary>
            <span className="qhub-chat__sources-more-label">{m.showMore(items.length - 3)}</span>
            <span className="qhub-chat__sources-less-label">{m.showLess}</span>
          </summary>
          <ul>{items.slice(3)}</ul>
        </details>
      )}
    </details>
  );
}

/** A course-scoped chat. The host supplies authenticated transport and LMS context. */
export default function AssistantChat(props) {
  // Remount the session when the host changes the learner or transport scope.
  return <AssistantChatSession key={props.storageKey || 'memory'} {...props} />;
}

function AssistantChatSession({
  courseKey, unitKey = null, courseTitle, unitTitle = null, sendMessage, startNewConversation, saveRating,
  storageKey = null, locale, courseUrl = null,
}) {
  const m = messagesFor(locale);
  const [threads, setThreads] = useState(() => restoreThreads(readSession(storageKey)));
  const [resetting, setResetting] = useState(false);
  const [resetFailed, setResetFailed] = useState(false);
  const inFlight = useRef(new Set());
  const end = useRef(null);
  const textareaId = useId();
  const thread = threads[courseKey] || emptyThread();
  const pending = thread.turns.some(turn => turn.pending);
  const lastTurn = thread.turns.at(-1);
  const failed = Boolean(lastTurn?.error);
  const length = messageLength(thread.draft);
  const tooLong = length > MAX_MESSAGE_LENGTH;

  function updateThread(key, update) {
    setThreads(previous => ({ ...previous, [key]: update(previous[key] || emptyThread()) }));
  }

  useEffect(() => {
    saveSession(storageKey, threads);
  }, [storageKey, threads]);

  useEffect(() => {
    end.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [courseKey, lastTurn?.id, lastTurn?.answer, lastTurn?.pending]);

  useEffect(() => setResetFailed(false), [courseKey]);

  async function deliver(key, turn) {
    if (inFlight.current.has(key)) return;
    inFlight.current.add(key);
    updateThread(key, current => ({ ...current, turns: current.turns.map(item => item.id === turn.id
      ? { ...item, pending: true, error: false, forbidden: false, interrupted: false, answer: '', sources: [] } : item) }));
    try {
      let partial = '';
      const response = await sendMessage(turn.request, { onDelta: delta => {
        partial += delta;
        updateThread(key, current => ({ ...current, turns: current.turns.map(item => item.id === turn.id
          ? { ...item, answer: partial } : item) }));
      } });
      updateThread(key, current => ({ ...current, turns: current.turns.map(item => item.id === turn.id
        ? { ...item, pending: false, answer: response.answer, sources: response.sources, answerId: response.answerId } : item) }));
    } catch (error) {
      updateThread(key, current => ({ ...current, turns: current.turns.map(item => item.id === turn.id
        ? { ...item, pending: false, error: true, forbidden: error?.status === 403 } : item) }));
    } finally {
      inFlight.current.delete(key);
    }
  }

  async function newConversation() {
    if (!courseKey || inFlight.current.has(courseKey) || resetting) return;
    setResetting(true);
    setResetFailed(false);
    try {
      await startNewThread(courseKey, startNewConversation, setThreads);
    } catch {
      setResetFailed(true);
    } finally {
      setResetting(false);
    }
  }

  function submit(event) {
    event?.preventDefault();
    const message = thread.draft.trim();
    if (!message || tooLong || !courseKey || inFlight.current.has(courseKey) || failed || resetting) return;
    const turn = {
      id: (thread.turns.at(-1)?.id || 0) + 1,
      question: message,
      unitTitle,
      request: { course_id: courseKey, unit_id: unitKey, message },
      pending: true,
    };
    updateThread(courseKey, current => ({ turns: [...current.turns, turn], draft: '' }));
    void deliver(courseKey, turn);
  }

  return (
    <section className="qhub-chat" aria-label={m.title} lang={m.lang}>
      <header className="qhub-chat__header">
        <div className="qhub-chat__identity"><span className="qhub-chat__mark" aria-hidden="true">Q</span><div><h2>{m.title}</h2><p>Quantum Hub</p></div></div>
        <div className="qhub-chat__context"><span>{m.course}</span><strong>{courseTitle || courseKey}</strong><p>{unitTitle || m.wholeCourse}</p></div>
      </header>

      <div className="qhub-chat__conversation" role="log" aria-label={m.conversation} aria-live="polite" aria-relevant="additions text">
        {thread.turns.length === 0 && (
          <div className="qhub-chat__welcome">
            <span className="qhub-chat__spark" aria-hidden="true">✦</span>
            <h3>{m.welcome}</h3>
            <p>{m.welcomeHint}</p>
            <p className="qhub-chat__welcome-context">{unitTitle ? <>{m.lessonContext} <strong>{unitTitle}</strong>.</> : m.courseContext}</p>
          </div>
        )}
        {thread.turns.map(turn => (
          <div className="qhub-chat__turn" key={`${courseKey}:${turn.id}`}>
            <article className="qhub-chat__message qhub-chat__message--user" aria-label={m.yourMessage}>
              <div className="qhub-chat__message-label">{m.you}{turn.unitTitle && <span>{turn.unitTitle}</span>}</div>
              <p>{turn.question}</p>
            </article>
            <article className="qhub-chat__message qhub-chat__message--assistant" aria-label={m.answer} aria-busy={turn.pending || false}>
              <div className="qhub-chat__message-label"><span className="qhub-chat__mini-mark" aria-hidden="true">✦</span> {m.assistant}</div>
              {turn.answer && <AssistantAnswer>{turn.answer}</AssistantAnswer>}
              {turn.pending ? <p className="qhub-chat__pending"><span className="qhub-chat__dots" aria-hidden="true"><i /><i /><i /></span>{m.pending}</p> : turn.error ? (
                <div className="qhub-chat__error" role="alert">
                  <p>{turn.forbidden ? m.forbidden : turn.interrupted ? m.interrupted : m.failed}</p>
                  {!turn.forbidden && <button type="button" onClick={() => void deliver(courseKey, turn)} disabled={pending}>{m.retry}</button>}
                </div>
              ) : <Sources sources={turn.sources} courseKey={courseKey} courseUrl={courseUrl} m={m} />}
              {typeof turn.answerId === 'string' && (
                <AnswerRating answerId={turn.answerId} rating={turn.rating} commented={turn.commented} m={m} saveRating={saveRating}
                  onSaved={(rating, commented) => updateThread(courseKey, current => ({
                    ...current, turns: current.turns.map(item => item.answerId === turn.answerId ? { ...item, rating, commented } : item),
                  }))} />
              )}
            </article>
          </div>
        ))}
        <div ref={end} />
      </div>

      <form className="qhub-chat__composer" onSubmit={submit}>
        <div className="qhub-chat__composer-heading">
          <label htmlFor={textareaId}>{m.question}</label>
          <button type="button" className="qhub-chat__clear" onClick={() => void newConversation()} disabled={!courseKey || pending || resetting}>{m.newConversation}</button>
        </div>
        {resetFailed && <p className="qhub-chat__error" role="alert">{m.newConversationFailed}</p>}
        <div className="qhub-chat__input-wrap">
          <textarea
            id={textareaId}
            value={thread.draft}
            placeholder={unitTitle ? m.askLesson : m.askCourse}
            rows={3}
            disabled={!courseKey}
            aria-invalid={tooLong}
            onChange={event => updateThread(courseKey, current => ({ ...current, draft: event.target.value }))}
            onKeyDown={event => {
              if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
            }}
            aria-describedby={`${textareaId}-help ${textareaId}-count`}
          />
          <button className="qhub-chat__send" type="submit" disabled={!courseKey || !thread.draft.trim() || tooLong || pending || failed || resetting} aria-label={m.send}>
            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m5 12 7-7 7 7M12 5v14" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
          </button>
        </div>
        <div className="qhub-chat__composer-meta">
          <p id={`${textareaId}-help`} className="qhub-chat__help">{tooLong ? m.tooLong(MAX_MESSAGE_LENGTH) : failed ? m.failedHelp : m.keys}</p>
          <p id={`${textareaId}-count`} className={`qhub-chat__count${tooLong ? ' qhub-chat__count--over' : ''}`}>{length}/{MAX_MESSAGE_LENGTH}</p>
        </div>
        <p className="qhub-chat__notice">{m.notice}</p>
      </form>
    </section>
  );
}
