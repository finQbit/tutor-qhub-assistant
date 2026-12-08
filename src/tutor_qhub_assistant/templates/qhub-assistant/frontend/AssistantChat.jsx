import React, { useEffect, useId, useRef, useState } from 'react';
import AssistantAnswer from './AssistantAnswer';
import { readSession, restoreThreads, saveSession } from './chat-session';
import './assistant.css';

const emptyThread = () => ({ turns: [], draft: '' });

function citationUrl(value) {
  if (typeof value !== 'string') return null;
  try {
    const url = new URL(value);
    return ['https:', 'http:'].includes(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
}

function Sources({ citations }) {
  if (!citations?.length) return null;
  const unique = citations.filter((source, index, sources) => sources.findIndex(
    item => item.course_id === source.course_id && item.unit_id === source.unit_id,
  ) === index);
  const items = unique.map(source => {
    const url = citationUrl(source.url);
    const label = <><span>{source.unit_title || source.unit_id}</span><small>{source.course_id} · {source.unit_id}</small></>;
    return (
      <li key={`${source.course_id}:${source.unit_id}`}>
        {url ? <a href={url} target="_blank" rel="noopener noreferrer">{label}</a> : <div>{label}</div>}
      </li>
    );
  });
  return (
    <div className="qhub-chat__sources">
      <p className="qhub-chat__sources-label">Źródła w kursach</p>
      <ul>{items.slice(0, 3)}</ul>
      {items.length > 3 && (
        <details className="qhub-chat__sources-more">
          <summary>
            <span className="qhub-chat__sources-more-label">Pokaż pozostałe ({items.length - 3})</span>
            <span className="qhub-chat__sources-less-label">Pokaż mniej</span>
          </summary>
          <ul>{items.slice(3)}</ul>
        </details>
      )}
    </div>
  );
}

/** A course-scoped chat. The host supplies authenticated transport and LMS context. */
export default function AssistantChat(props) {
  // Remount the session when the host changes the learner or transport scope.
  return <AssistantChatSession key={props.storageKey || 'memory'} {...props} />;
}

function AssistantChatSession({ courseKey, unitKey = null, courseTitle, unitTitle = null, sendMessage, storageKey = null }) {
  const [threads, setThreads] = useState(() => restoreThreads(readSession(storageKey)));
  const inFlight = useRef(new Set());
  const end = useRef(null);
  const textareaId = useId();
  const thread = threads[courseKey] || emptyThread();
  const pending = thread.turns.some(turn => turn.pending);
  const lastTurn = thread.turns.at(-1);
  const failed = Boolean(lastTurn?.error);

  function updateThread(key, update) {
    setThreads(previous => ({ ...previous, [key]: update(previous[key] || emptyThread()) }));
  }

  useEffect(() => {
    saveSession(storageKey, threads);
  }, [storageKey, threads]);

  useEffect(() => {
    end.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [courseKey, thread.turns]);

  async function deliver(key, turn) {
    if (inFlight.current.has(key)) return;
    inFlight.current.add(key);
    updateThread(key, current => ({ ...current, turns: current.turns.map(item => item.id === turn.id
      ? { ...item, pending: true, error: false, interrupted: false, answer: '', citations: [] } : item) }));
    try {
      let partial = '';
      const response = await sendMessage(turn.request, { onDelta: delta => {
        partial += delta;
        updateThread(key, current => ({ ...current, turns: current.turns.map(item => item.id === turn.id
          ? { ...item, answer: partial } : item) }));
      } });
      if (!response || typeof response.answer !== 'string') throw new Error('Invalid response');
      updateThread(key, current => ({ ...current, turns: current.turns.map(item => item.id === turn.id
        ? { ...item, pending: false, answer: response.answer, citations: response.citations || [] } : item) }));
    } catch {
      updateThread(key, current => ({ ...current, turns: current.turns.map(item => item.id === turn.id
        ? { ...item, pending: false, error: true } : item) }));
    } finally {
      inFlight.current.delete(key);
    }
  }

  function clearView() {
    if (!courseKey || inFlight.current.has(courseKey)) return;
    updateThread(courseKey, emptyThread);
  }

  function submit(event) {
    event?.preventDefault();
    const message = thread.draft.trim();
    if (!message || !courseKey || inFlight.current.has(courseKey) || failed) return;
    const turn = {
      id: (thread.turns.at(-1)?.id || 0) + 1,
      question: message,
      unitTitle,
      request: { course_key: courseKey, unit_key: unitKey, message },
      pending: true,
    };
    updateThread(courseKey, current => ({ turns: [...current.turns, turn], draft: '' }));
    void deliver(courseKey, turn);
  }

  return (
    <section className="qhub-chat" aria-label="Asystent kursu">
      <header className="qhub-chat__header">
        <div className="qhub-chat__identity"><span className="qhub-chat__mark" aria-hidden="true">Q</span><div><h2>Asystent kursu</h2><p>Quantum Hub</p></div></div>
        <div className="qhub-chat__context"><span>KURS</span><strong>{courseTitle || courseKey}</strong><p>{unitTitle || 'Cały kurs'}</p></div>
      </header>

      <div className="qhub-chat__conversation" role="log" aria-label="Rozmowa" aria-live="polite" aria-relevant="additions text">
        {thread.turns.length === 0 && (
          <div className="qhub-chat__welcome">
            <span className="qhub-chat__spark" aria-hidden="true">✦</span>
            <h3>Co chcesz lepiej zrozumieć?</h3>
            <p>Zapytaj o zagadnienie z kursu, poproś o przykład lub wyjaśnienie krok po kroku.</p>
            <p className="qhub-chat__welcome-context">{unitTitle ? <>Rozmawiamy w kontekście lekcji <strong>{unitTitle}</strong>.</> : 'Możesz pytać o cały kurs.'}</p>
          </div>
        )}
        {thread.turns.map(turn => (
          <div className="qhub-chat__turn" key={`${courseKey}:${turn.id}`}>
            <article className="qhub-chat__message qhub-chat__message--user" aria-label="Twoja wiadomość">
              <div className="qhub-chat__message-label">Ty{turn.unitTitle && <span>{turn.unitTitle}</span>}</div>
              <p>{turn.question}</p>
            </article>
            <article className="qhub-chat__message qhub-chat__message--assistant" aria-label="Odpowiedź asystenta" aria-busy={turn.pending || false}>
              <div className="qhub-chat__message-label"><span className="qhub-chat__mini-mark" aria-hidden="true">✦</span> Asystent</div>
              {turn.answer && <AssistantAnswer>{turn.answer}</AssistantAnswer>}
              {turn.pending ? <p className="qhub-chat__pending"><span className="qhub-chat__dots" aria-hidden="true"><i /><i /><i /></span>Przygotowuję odpowiedź…</p> : turn.error ? (
                <div className="qhub-chat__error" role="alert">
                  <p>{turn.interrupted ? 'Odświeżenie strony przerwało odbieranie odpowiedzi. Możesz ponowić pytanie.' : 'Nie udało się uzyskać odpowiedzi. Spróbuj ponownie.'}</p>
                  <button type="button" onClick={() => void deliver(courseKey, turn)} disabled={pending}>Ponów wysyłanie</button>
                </div>
              ) : <Sources citations={turn.citations} />}
            </article>
          </div>
        ))}
        <div ref={end} />
      </div>

      <form className="qhub-chat__composer" onSubmit={submit}>
        <div className="qhub-chat__composer-heading">
          <label htmlFor={textareaId}>Twoje pytanie</label>
          <button type="button" className="qhub-chat__clear" onClick={clearView} disabled={pending || (!thread.turns.length && !thread.draft)} aria-describedby={`${textareaId}-clear-help`}>Wyczyść widok</button>
        </div>
        <div className="qhub-chat__input-wrap">
          <textarea
            id={textareaId}
            value={thread.draft}
            placeholder={unitTitle ? 'Zapytaj o tę lekcję…' : 'Zapytaj o kurs…'}
            maxLength={8000}
            rows={3}
            disabled={!courseKey}
            onChange={event => updateThread(courseKey, current => ({ ...current, draft: event.target.value }))}
            onKeyDown={event => {
              if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
            }}
            aria-describedby={`${textareaId}-help`}
          />
          <button className="qhub-chat__send" type="submit" disabled={!courseKey || !thread.draft.trim() || pending || failed} aria-label="Wyślij wiadomość">
            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m5 12 7-7 7 7M12 5v14" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
          </button>
        </div>
        <p id={`${textareaId}-help`} className="qhub-chat__help">{failed ? 'Ponów wysłanie lub wyczyść widok, aby kontynuować rozmowę.' : 'Enter — wyślij · Shift + Enter — nowa linia'}</p>
        <p id={`${textareaId}-clear-help`} className="qhub-chat__clear-help">Asystent pamięta rozmowę także po wyczyszczeniu panelu.</p>
        <p className="qhub-chat__notice">Asystent może się mylić. Sprawdzaj odpowiedzi w materiałach kursu.</p>
      </form>
    </section>
  );
}
