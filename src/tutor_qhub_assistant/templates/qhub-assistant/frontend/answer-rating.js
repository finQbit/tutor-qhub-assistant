export function beginSave(state, answerId, rating, withComment = false) {
  const body = { answer_id: answerId, rating };
  if (withComment) body.comment = state.comment;
  return { comment: state.comment, body, saving: true };
}

export function failSave(state, status) {
  return { ...state, saving: false, error: true, retry: status !== 403 && status !== 404 };
}
