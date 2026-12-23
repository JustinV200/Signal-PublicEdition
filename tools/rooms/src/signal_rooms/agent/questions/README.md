# signal_rooms.agent.questions

A room agent's question to the member who asked. `relay` (runner's PC) posts it and hands the
answer to the run; `AskerQuestions` (asker's PC) shows it to the owner and posts the answer.

Depends on `agent.port`, `agent.rules`, `chat`, `sessions_cli` and `store`.
