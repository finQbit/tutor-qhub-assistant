import React, { useState } from 'react';
import { beginSave, failSave } from './answer-rating';
import { MAX_MESSAGE_LENGTH } from './chat-session';

export default function AnswerRating({ answerId, rating, commented, saveRating, onSaved, m }) {
  const [state, setState] = useState({});

  async function submit(value, withComment) {
    const next = beginSave(state, answerId, value, withComment);
    setState(next);
    try {
      await saveRating(next.body);
    } catch (error) {
      setState(failSave(next, error?.status));
      return;
    }
    onSaved(value, 'comment' in next.body);
    setState({});
  }

  return <RatingView state={state} rating={rating} commented={commented} m={m} submit={submit}
    edit={comment => setState({ comment })} />;
}

export function RatingView({ state, rating, commented, m, submit, edit }) {
  const length = [...(state.comment ?? '')].length;
  const over = length > MAX_MESSAGE_LENGTH;
  const disabled = state.saving || (state.error && !state.retry);
  return (
    <div className="qhub-rating">
      {['up', 'down'].map(value => (
        <button key={value} type="button" aria-label={m[value]} aria-pressed={rating === value}
          disabled={disabled} onClick={() => submit(value)}>
          {value === 'up' ? '👍' : '👎'}
        </button>
      ))}
      {commented && m.thanks}
      {rating && !commented && (state.comment === undefined ? (
        <button type="button" disabled={disabled} onClick={() => edit('')}>{m.addComment}</button>
      ) : (
        <div>
          <textarea aria-label={m.comment} aria-invalid={over} value={state.comment}
            disabled={disabled} onChange={event => edit(event.target.value)} />
          <span className={over ? 'qhub-chat__count--over' : ''}>{length}/{MAX_MESSAGE_LENGTH}</span>
          <button type="button" disabled={disabled || over || !length}
            onClick={() => submit(rating, true)}>{m.sendComment}</button>
        </div>
      ))}
      {state.error && (
        <div role="alert" className="qhub-chat__error">
          {m.ratingFailed}
          {state.retry && <button type="button" onClick={() => submit(state.body.rating, 'comment' in state.body)}>{m.retryRating}</button>}
        </div>
      )}
    </div>
  );
}
