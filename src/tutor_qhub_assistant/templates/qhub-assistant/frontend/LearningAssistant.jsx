import React, { useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import { getAuthenticatedUser } from '@edx/frontend-platform/auth';
import AssistantChat from './AssistantChat';
import { readSession, saveSession } from './chat-session';
import { sendChat } from './chat-transport';
import './learning-assistant.css';

async function sendPreviewMessage({ course_key, unit_key, message }) {
  await new Promise(resolve => setTimeout(resolve, 650));
  return {
    answer: `To przykładowa odpowiedź mocka — model AI nie został wywołany.\n\nTwoje pytanie: ${message}\n\nKurs: ${course_key}\n\n${unit_key ? `Jednostka: ${unit_key}` : 'Obecnie nie przeglądasz żadnej konkretnej lekcji.'}`,
    route: 'answer',
    citations: [],
  };
}

// The local preview adapter holds the backend credential; the browser sends only learner context.

/** Tutor's env.config patch binds the build-time adapter URL; empty keeps the browser mock. */
export const withApiUrl = apiUrl => function QhubLearningAssistant() {
  return <LearningAssistant apiUrl={apiUrl} />;
};

export default function LearningAssistant({ apiUrl = '' }) {
  const username = getAuthenticatedUser()?.username;
  const storageKey = username
    ? `qhub-assistant:v1:learning:${encodeURIComponent(username)}:${apiUrl || 'mock'}` : null;
  return <LearningAssistantSession key={storageKey || 'memory'} apiUrl={apiUrl} storageKey={storageKey} />;
}

function LearningAssistantSession({ apiUrl, storageKey }) {
  const openKey = storageKey ? `${storageKey}:open` : null;
  const { courseId, sequenceId, unitId } = useParams();
  const [isOpen, setIsOpen] = useState(() => readSession(openKey) === true);
  const button = useRef(null);
  const close = useRef(null);
  const panelId = React.useId();
  // ponytail: the preview has no LMS to map vertical→sequential, so the adapter gets the sequence key.
  const lessonKey = apiUrl ? sequenceId : unitId;
  const send = apiUrl ? (request, options) => sendChat(apiUrl, request, options) : sendPreviewMessage;

  useEffect(() => {
    saveSession(openKey, isOpen);
  }, [openKey, isOpen]);

  useEffect(() => {
    if (!isOpen || !courseId) return undefined;
    close.current?.focus();
    function handleEscape(event) {
      if (event.key === 'Escape') {
        setIsOpen(false);
        button.current?.focus();
      }
    }
    document.addEventListener('keydown', handleEscape);
    return () => document.removeEventListener('keydown', handleEscape);
  }, [isOpen, courseId]);

  if (!courseId) return null;
  return (
    <>
      <button ref={button} type="button" className="btn btn-outline-primary btn-sm mx-2" aria-expanded={isOpen} aria-controls={panelId} onClick={() => setIsOpen(open => !open)}>Asystent</button>
      <aside id={panelId} className="qhub-learning-assistant" aria-label="Panel asystenta kursu" hidden={!isOpen} lang="pl">
        <div className="qhub-learning-assistant__bar">
          <span>{apiUrl ? 'Tryb testowy · lokalny asystent' : 'Tryb testowy · odpowiedzi przykładowe'}</span>
          <button ref={close} type="button" aria-label="Zamknij asystenta" onClick={() => { setIsOpen(false); button.current?.focus(); }}>Zamknij</button>
        </div>
        <AssistantChat storageKey={storageKey} courseKey={courseId} unitKey={lessonKey || null} courseTitle={courseId} unitTitle={lessonKey ? 'Bieżąca lekcja' : null} sendMessage={send} />
      </aside>
    </>
  );
}
