# spotify_yandex

## Рабочий процесс

**OpenSpec ведёт пайплайн. Скиллы Покока закрывают то, чего в пайплайне нет.**

- Планирование, спеки, реализация, архивация — только через `/opsx:*` (explore → propose → ревью человеком → apply → archive).
- Ревью кода, отладка, TDD, прототипы, исследования, проектирование модулей, доменная модель, ручные шаги для человека — через скиллы `mattpocock-skills`.
- **Не использовать** `to-spec`, `to-tickets`, `triage`, `implement`, `wayfinder`, `grill-with-docs`: их роль выполняет OpenSpec.
- Единица работы — изменение в `openspec/changes/`, а не тикет в `.scratch/`.

Полная инструкция с разбором по шагам: `WORKFLOW.md`. Сам пайплайн и формат спек: `OPENSPEC.md`.

## Agent skills

### Domain docs

Single-context: `CONTEXT.md` и `docs/adr/` в корне репозитория. См. `docs/agents/domain.md`.
