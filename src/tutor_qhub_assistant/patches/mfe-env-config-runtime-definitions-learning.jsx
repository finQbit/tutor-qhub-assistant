{% if QHUB_LEARNING_ASSISTANT_DIAGNOSTIC %}
{% raw %}
const React = await import('react');
const { useLocation, useParams } = await import('react-router-dom');

function QhubLearningAssistantDiagnostic() {
  const { pathname } = useLocation();
  const { courseId, sequenceId, unitId } = useParams();
  const [isOpen, setIsOpen] = React.useState(false);
  const buttonRef = React.useRef(null);
  const closeRef = React.useRef(null);
  const panelId = React.useId();
  const titleId = React.useId();

  React.useEffect(() => {
    if (!isOpen) {
      return undefined;
    }

    closeRef.current?.focus();
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setIsOpen(false);
        buttonRef.current?.focus();
      }
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [isOpen]);

  return (
    <>
      <button
        ref={buttonRef}
        type="button"
        className="btn btn-outline-primary btn-sm mx-2"
        aria-expanded={isOpen}
        aria-controls={panelId}
        onClick={() => setIsOpen(open => !open)}
      >
        Test asystenta
      </button>
      {isOpen && (
        <aside
          id={panelId}
          aria-labelledby={titleId}
          lang="pl"
          className="bg-white border rounded shadow p-3"
          style={{
            position: 'fixed',
            bottom: '1rem',
            right: '1rem',
            width: 'min(28rem, calc(100vw - 2rem))',
            maxHeight: '50vh',
            overflow: 'auto',
            overflowWrap: 'anywhere',
            zIndex: 1030,
          }}
        >
          <div className="d-flex align-items-center justify-content-between mb-2">
            <h2 id={titleId} className="h4 mb-0">Test asystenta</h2>
            <button
              ref={closeRef}
              type="button"
              className="btn btn-outline-secondary btn-sm ml-2"
              onClick={() => {
                setIsOpen(false);
                buttonRef.current?.focus();
              }}
            >
              Zamknij
            </button>
          </div>
          <dl className="mb-0">
            {Object.entries({ pathname, courseId, sequenceId, unitId }).map(([name, value]) => (
              <React.Fragment key={name}>
                <dt>{name}</dt>
                <dd><code>{value || '(brak parametru trasy)'}</code></dd>
              </React.Fragment>
            ))}
          </dl>
        </aside>
      )}
    </>
  );
}
{% endraw %}
{% else %}
const QhubLearningAssistantDiagnostic = () => null;
{% endif %}
