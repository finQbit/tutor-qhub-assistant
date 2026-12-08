# Assistant UI backlog

## Clickable lesson sources

- [x] Make each source card open the cited lesson in Open edX.
- A source with Open edX keys links to Learning's `/course/<course key>/<usage key>`; Learning redirects a unit key to its sequence. A source from another course shows its `course_title` when the event carries it.
- [ ] Done: clicking a source in a running stack opens the correct course and unit, including a source from another enrolled course. Needs the assistant's Open edX keys (A2.2).

## Open edX theme

- [x] Make the assistant follow the active Open edX light or dark theme.
- The panel uses Paragon tokens with fallbacks for the standalone preview. The preview has a light/dark selector.
- Verified with Indigo light and dark styles: headings, messages, input, formulas, source cards and error states have readable contrast.
- Theme attribute changes update the panel without resetting its state. The host's own theme switch may still reload Learning.
- [x] Preserve the conversation, draft and open panel across that reload using tab-local storage scoped to the learner. Interrupted questions remain available for explicit retry.

## Citation placement

- [ ] Define when an answer needs a citation and where to display it.
- Repeated `(Lesson: ..., unit_id)` references currently come from the model's answer text, separately from the source cards.
- Consider one citation per supported claim or paragraph, and one shared reference for a procedure based on a single lesson.
- Decide when the source cards are sufficient and when inline citations help. Avoid repeating the same reference after every step.
- Apply the agreed rules in the backend answer contract and prompt; do not strip references from arbitrary answer text in the UI.
- Done: review course explanations and multi-step instructions, including an answer with multiple sources, against the agreed citation rules.

## Start a fresh conversation

- [x] **New conversation** posts `{course_id}` to `chat/new`. After the server confirms, the panel clears that course's cached turns; if the request fails, it keeps the visible history. It replaces the former "clear view" action.
- [ ] Backend contract (A2.3): starting fresh model context for the current learner and course, keeping previous conversations stored.
- Done: the next question has no previous conversation in the model context, while the old conversation remains stored.
