# Review 03, security cycle 1

Status: clean

## Sécurité
- [minor] [missing-mitigation] tests/test_prompts.py:215 `test_every_text_of_the_card_is_escaped`: the test escapes title, description, override and comment, but not the parameter values (`subject`, `goal`, `audience`). The escaping is in `app/orchestrator/prompts.py` `user_message` and works today. But if it were removed from the parameters, no test would fail, and these are 1 000-character fields controlled by whoever writes the card (M5). Fix: add a parameter value containing `</parametres></carte>` to the test and assert `count("</parametres>") == 1`.
- [minor] [injection] app/orchestrator/prompts.py `user_message`: a parameter value can contain line breaks. It can therefore fake extra `nom: valeur` lines inside `<parametres>`. It cannot leave the envelope. Defence in depth: replace `\n` with a space in parameter values. This was already raised in review 03-1.
- [minor] [hardening] app/orchestrator/prompts.py `user_message`: the attributes `auteur="…"` and `date="…"` are not escaped. This is harmless today: `Actor` is a closed literal and the date comes from `isoformat()` on the server. Escape them anyway, in case either type ever widens. This was already raised in review 03-1.
- [minor] [cost] app/orchestrator/prompts.py `user_message`: the whole thread goes into the message with no limit on the number of comments. A comment can be up to 10 000 characters, so a long thread inflates the input of every run. Only someone with `user` access can write such a thread, and `max_budget_usd` per run caps the cost. Worth capping later, for example to the last N comments, with a note in the envelope that older ones were left out.
- [minor] [missing-mitigation] app/orchestrator/results.py:40 `output_schema` is still `NotImplementedError`. M4 depends on it: the schema passed to the SDK has to refuse extra fields and carry no path field. Its implementation and test must be assigned explicitly to ticket 04 or 05.

## Open questions
1. Who implements and tests `results.output_schema`? Recommended answer: ticket 04, with a test that the schema has `additionalProperties: false` and no path field, for both models.
2. Should the parameter-escaping test be added now? Recommended answer: yes, as a `tests-fix` or with the next ticket that touches `tests/test_prompts.py`. It is not blocking, because the control works today.
