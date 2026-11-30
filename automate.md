# Skill automation: Food Surplus AI

When a task matches a row, call that skill first and name it in one line. Where
`~/.claude/automate.md` exists, these rows add to it and win where they differ. If a skill is
not installed, say so and carry on.

## Process

| When | Skill |
|---|---|
| Any coding task | `ponytail:ponytail` |
| New feature or behaviour change with open design questions | `superpowers:brainstorming` |
| Approved design needs a multi-step plan | `superpowers:writing-plans` |
| Carrying out a written plan | `superpowers:executing-plans` |
| Writing feature or bugfix code | `superpowers:test-driven-development` |
| Bug, failing test, unexpected behaviour | `superpowers:systematic-debugging` |
| About to say done, fixed or passing | `superpowers:verification-before-completion` |
| Feature finished, or before merge | `code-review` |

## This project

| When | Skill |
|---|---|
| Charts, the waste-avoided counter, any data display | `dataviz` |
| Design or audit a Streamlit screen | `impeccable` |
| Screens under worst-case data (no NGOs, a 500-meal batch, long names) | `break-ui` |
| Seeing a change in the running app | `run` |
| Naming an entity or term | `domain-modeling` |
| Boundaries between intake, matching, routing and app | `codebase-design` |
| Code that calls Claude or the Anthropic API | `claude-api` |
| Photo uploads, free-text input, API keys | `security-audit` |
| Reviewing a branch for vulnerabilities | `security-review` |
| Editing `CLAUDE.md`, `skill.md` or this file | `writing-for-agents` |

## Limits

Running a skill grants no new permission. Ask the person you are working with before
installing, committing, pushing, deploying, sending anything or spending money (paid LLM
calls included).
