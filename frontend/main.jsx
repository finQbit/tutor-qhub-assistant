import React, { useCallback, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import AssistantChat from '../src/tutor_qhub_assistant/templates/qhub-assistant/frontend/AssistantChat';
import { sendChat } from '../src/tutor_qhub_assistant/templates/qhub-assistant/frontend/chat-transport';
import './preview.css';

function Preview() {
  const [context, setContext] = useState(null);
  const [initialError, setInitialError] = useState('');
  const [courseKey, setCourseKey] = useState('');
  const [unitKey, setUnitKey] = useState('');
  const [scenario, setScenario] = useState('answer');

  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/dev/context', { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error('Nie można uruchomić lokalnego podglądu. Sprawdź log serwera.');
        return response.json();
      })
      .then(value => {
        setContext(value);
        setCourseKey(value.courses[0].key);
      })
      .catch(error => { if (error.name !== 'AbortError') setInitialError(error.message); });
    return () => controller.abort();
  }, []);

  const sendMessage = useCallback((payload, options) => sendChat('/api/qhub-assistant/v1/chat', payload, {
    ...options, headers: { 'X-Qhub-Preview-Scenario': scenario },
  }), [scenario]);

  if (!context) return <main className="preview-loading" role="status">{initialError || 'Uruchamianie pracowni…'}</main>;
  const course = context.courses.find(item => item.key === courseKey);
  const unit = course.units.find(item => item.key === unitKey);

  return (
    <div className="preview-app">
      <header className="preview-header">
        <a className="preview-brand" href="/" aria-label="Quantum Hub — pracownia asystenta"><span aria-hidden="true">Q</span>Quantum Hub</a>
        <span className={`preview-mode ${context.mode === 'mock' ? '' : 'preview-mode--live'}`}>
          <span aria-hidden="true" />{context.mode === 'mock' ? 'Mock lokalny' : 'Backend PoC'}
        </span>
      </header>
      <main className="preview-layout">
        <aside className="preview-sidebar" aria-label="Ustawienia podglądu">
          <p className="preview-eyebrow">Lokalny podgląd</p>
          <h1>Pracownia<br /> asystenta</h1>
          <p className="preview-intro">Sprawdź rozmowę w kontekście kursu. Bez uruchamiania Open edX.</p>
          <section className="preview-controls" aria-labelledby="context-heading">
            <h2 id="context-heading">Kontekst rozmowy</h2>
            <label htmlFor="preview-course">Kurs</label>
            <select id="preview-course" value={courseKey} onChange={event => { setCourseKey(event.target.value); setUnitKey(''); }}>
              {context.courses.map(item => <option key={item.key} value={item.key}>{item.title}</option>)}
            </select>
            <label htmlFor="preview-unit">Lekcja</label>
            <select id="preview-unit" value={unitKey} onChange={event => setUnitKey(event.target.value)}>
              <option value="">Bez konkretnej lekcji</option>
              {course.units.map(item => <option key={item.key} value={item.key}>{item.title}</option>)}
            </select>
            {context.mode === 'mock' && <>
              <label htmlFor="preview-scenario">Sytuacja testowa</label>
              <select id="preview-scenario" value={scenario} onChange={event => setScenario(event.target.value)}>
                <option value="answer">Zwykła odpowiedź</option>
                <option value="slow">Wolna odpowiedź</option>
                <option value="error">Błąd połączenia</option>
              </select>
            </>}
          </section>
          <section className="preview-controls" aria-label="Wygląd podglądu">
            <label htmlFor="preview-theme">Motyw formularza</label>
            <select id="preview-theme" defaultValue="light" onChange={event => document.documentElement.setAttribute('data-paragon-theme-variant', event.target.value)}>
              <option value="light">Jasny</option>
              <option value="dark">Ciemny</option>
            </select>
          </section>
          <div className="preview-note">
            <strong>{context.mode === 'mock' ? 'Odpowiedzi są przykładowe' : 'Odpowiada lokalny agent'}</strong>
            <p>{context.mode === 'mock' ? 'Mock służy do oceny formularza. Nie wywołuje modelu AI.' : 'Zapytania trafiają do uruchomionego przez Ciebie backendu i mogą wywoływać model AI.'}</p>
            <p>Konta, zapisy i kontekst to jawne dane testowe. Podgląd nie sprawdza logowania w LMS.</p>
          </div>
        </aside>
        <section className="preview-chat" aria-label="Podgląd formularza rozmowy">
          <AssistantChat storageKey={`qhub-assistant:v1:preview:${context.mode}`} courseKey={course.key} courseTitle={course.title} unitKey={unit?.key || null} unitTitle={unit?.title || null} sendMessage={sendMessage} />
          <p className="preview-footnote">Rozmowa i szkic pytania przetrwają odświeżenie w tej karcie. Backend PoC może zachować własną historię.</p>
        </section>
      </main>
    </div>
  );
}

createRoot(document.getElementById('root')).render(<Preview />);
