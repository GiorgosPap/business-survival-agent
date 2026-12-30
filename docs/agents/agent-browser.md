# Giving the agent a browser

This is how you drive a page in the app, and ask it questions.

It uses [agent-browser](https://github.com/vercel-labs/agent-browser), a CLI
built for exactly this — one command per action, an answer on stdout.

## Once, per machine

```bash
npm install -g agent-browser
agent-browser install
```

## Start the app

Use the mock API, in one terminal. It gives every question the same made-up
café answer in a few seconds, without Ollama, Docker or the MCP servers:

```bash
uv run python scripts/mock_api.py
```

Start the UI in a second terminal, with Node 22:

```bash
cd ui
npm run dev
```

The examples below use `http://localhost:5173`. If another app has that port,
Vite takes the next free one: use the address that it prints.

## Asking your own question

A screenshot is pixels. To verify a fix you need a yes or a no, so read the
DOM:

```bash
agent-browser open http://localhost:5173
agent-browser find label "Your question" fill "Would a café survive at 1200 N Milwaukee Ave?"
agent-browser find role button click --name Ask

# Wait for the Run to end with an answer.
agent-browser wait '[aria-label="Answer"]'

# What does the answer card say? The mock answer is always 61%.
agent-browser get text '[aria-label="Answer"]'

# Which steps did the Run show, and did any fail?
agent-browser get text '[aria-label="Steps"]'
agent-browser get count '[aria-label="Steps"] [aria-label="failed"]'

# Did anything break?
agent-browser errors
agent-browser console

agent-browser close
```

If the `wait` times out, read the page with `agent-browser get text main`. A
Run that fails shows "No answer this time" and the reason, not an answer card.

To see the raw events of each tool step, open `http://localhost:5173/?debug=1`.
Quote the address in the shell.

The commands worth knowing: `open`, `click`, `fill`,
`find <role|text|label|placeholder> …`, `wait`, `get text|html|attr|count|url`,
`is visible|enabled|checked`, `eval`, `snapshot` (the accessibility tree, with
refs), `screenshot`, `console`, `errors`, `close`. `agent-browser --help` has
the rest.

**Ask the page, do not ask the person.** A change you have not looked at is a
change you are reporting on trust.

Screenshots are PR evidence: a before and an after for a change that shows in
the UI.

## Two things that will bite you

**The Ask button is off when the box is empty, and while a Run is going.**
Fill the box first. For a second question, wait for the first answer. A second
question adds a second answer card, so wait for the count to reach 2.

**Vite re-optimizes on the first load.** On a fresh checkout, the first page
load can find dependencies that Vite has not pre-bundled, and then the page
reloads in the middle of your commands. Open the page once and throw that load
away before you start.
