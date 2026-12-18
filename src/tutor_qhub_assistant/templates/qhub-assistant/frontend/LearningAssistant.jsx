import React, { useEffect, useRef, useState } from 'react';
import { useHref, useParams } from 'react-router-dom';
import { getConfig } from '@edx/frontend-platform';
import { fetchAuthenticatedUser, getAuthenticatedUser } from '@edx/frontend-platform/auth';
import { useIntl } from '@edx/frontend-platform/i18n';
import AssistantChat from './AssistantChat';
import { messagesFor } from './chat-messages';
import { readSession, saveSession } from './chat-session';
import { saveRating, sendChat, startNewConversation } from './chat-transport';
import './learning-assistant.css';

// An expired session token gets 401; frontend-platform refreshes the JWT cookie, then the panel retries once.
const refresh = () => fetchAuthenticatedUser({ forceRefresh: true });

/**
 * QHUB_ASSISTANT_URL comes from the LMS's MFE_CONFIG, which frontend-platform merges into getConfig()
 * after env.config loads and before APP_READY; so it is read at render, not at module load. Without
 * it (unset, or the config API failed), the panel renders nothing.
 */
export default function LearningAssistant() {
  const assistantUrl = getConfig().QHUB_ASSISTANT_URL;
  if (!assistantUrl) return null;
  const username = getAuthenticatedUser()?.username;
  const storageKey = username
    ? `qhub-assistant:v2:learning:${encodeURIComponent(username)}:${assistantUrl}` : null;
  return <LearningAssistantSession key={storageKey || 'memory'} assistantUrl={assistantUrl} storageKey={storageKey} />;
}

function LearningAssistantSession({ assistantUrl, storageKey }) {
  const openKey = storageKey ? `${storageKey}:open` : null;
  const { courseId, unitId } = useParams();
  const { locale } = useIntl();
  const m = messagesFor(locale);
  const courseUrl = useHref('/course');
  const [isOpen, setIsOpen] = useState(() => readSession(openKey) === true);
  const button = useRef(null);
  const close = useRef(null);
  const panelId = React.useId();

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
      <button ref={button} type="button" className="btn btn-outline-primary btn-sm mx-2" aria-expanded={isOpen} aria-controls={panelId} onClick={() => setIsOpen(open => !open)}>{m.open}</button>
      <aside id={panelId} className="qhub-learning-assistant" aria-label={m.panel} hidden={!isOpen} lang={m.lang}>
        <div className="qhub-learning-assistant__bar">
          <button ref={close} type="button" aria-label={m.closeLabel} onClick={() => { setIsOpen(false); button.current?.focus(); }}>{m.close}</button>
        </div>
        <AssistantChat
          storageKey={storageKey}
          locale={locale}
          courseKey={courseId}
          unitKey={unitId || null}
          courseTitle={courseId}
          unitTitle={unitId ? m.currentLesson : null}
          courseUrl={courseUrl}
          saveRating={body => saveRating(assistantUrl, body, { refresh })}
          sendMessage={(request, options) => sendChat(assistantUrl, request, { ...options, refresh })}
          startNewConversation={course => startNewConversation(assistantUrl, course, { refresh })}
        />
      </aside>
    </>
  );
}
