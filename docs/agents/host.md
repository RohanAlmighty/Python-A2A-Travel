# 🧭 Host Agent

Routes traveler questions to specialist agents discovered through their A2A Agent Cards.

> ✅ **Status:** Routing, multi-turn confirmations, CLI, A2A server, and web UI built.

## 🎯 Responsibilities

- Discover the Bookings (`9001`) and Support (`9002`) Agent Cards over A2A.
- Route each question with one Gemini Decision 2 `choice` question over the discovered skills, plus `other`.
- Send the question to the chosen specialist over A2A and return its reply unchanged.
- Answer out-of-scope questions with a list of what the Host can help with. No specialist is called.
- Forward the traveler's reply to a specialist that is waiting for input, without routing it again.
- Serve the A2A API and the web UI on port `8000` by default.

## 🔀 Routing

| Setting | Value |
| --- | --- |
| Model | `gemini-decision-2` (`routing` in `models.json`), Decisions API on `v1beta` |
| Question | `route`, type `choice`, asked on every message unless a specialist is waiting for a reply |
| Input | The message. For a follow-up, also the last exchange with a specialist, so "the second one" can be understood. |
| Options | Each discovered skill ID, described by its name and description from the card, plus `other` |
| Threshold | `0.5` (`ROUTE_CONFIDENCE_THRESHOLD`). A skill must hold a majority of the probability. |

Skill descriptions come from the Agent Cards, so a new specialist with new skills needs no routing code change.

### Why the threshold is 0.5

Live checks showed that out-of-scope questions score `other` at about 0.99. Real support questions split between a support skill and `other`: with the first skill descriptions, a checked-bag complaint scored `search_past_cases` at 0.58 with `other` at 0.39, and a hotel double charge scored `issue_refund` at 0.69. A 0.6 threshold sent those valid requests to the out-of-scope reply, so the threshold is 0.5. Naming common problems in the `search_past_cases` description later raised the checked-bag score to 0.98, so improve a description before changing the threshold. The `other` option handles scope, and the threshold only guards against a split between skills.

## 📡 Delegation

- The Host sends one `SendMessageRequest` over the `HTTP+JSON` binding and waits for the final task. It streams when the specialist's card supports it, so it can pass on `hop_sent` and `hop_received` steps. Support streams; Bookings does not.
- The Host takes the traveler's email from the signed-in session and sends it in request metadata as `traveler_email`, the key the specialists read. A client cannot choose another traveler.
- The specialist's reply passes through unchanged. The Host does not rewrite it, so amounts and booking references stay exact.
- The specialist's A2A task state is returned with the reply.

## 🔁 Multi-Turn Conversations

- When a specialist returns `TASK_STATE_INPUT_REQUIRED`, the Host remembers the paused task for that conversation (`context_id`).
- The next message in the conversation goes straight to that specialist and answers the same task.
- If that call fails, the Host keeps waiting, so the reply can be sent again.
- Specialists get their own conversation ID, which stays the same across turns so they keep their history. Canceling a Host task changes it, so a later "yes" cannot confirm the old booking.
- A conversation belongs to the traveler who started it. Messages from another traveler are rejected.

## 🧩 Modules

| Module | Role |
| --- | --- |
| `discovery.py` | Fetches Agent Cards and indexes skills by ID. Rejects duplicate skill IDs. |
| `routing.py` | Builds the choice question and calls the Decisions API. Holds the threshold. |
| `delegate.py` | Sends one message to a specialist over A2A and reads the reply and task state. |
| `agent.py` | Holds conversation state. Routes a message, or forwards it to the waiting specialist. |
| `cli.py` | Command-line runner that prints the route and the reply, and prompts for confirmations. |
| `agent_card.py` | Host Agent Card and skill. |
| `executor.py` | A2A executor that maps Host answers to task states. |
| `server.py` | A2A REST server and web page on port `8000`. |
| `accounts.py` | User accounts and sessions in their own store. Hashes passwords with scrypt and creates the demo accounts from the environment. |
| `auth.py` | `/auth/*` routes and the middleware that requires a session on A2A routes. Includes the sign-in rate limit. |
| `reset.py` | Token-protected `/reset` and `/reset/all` routes that re-seed the databases. |
| `web_page.py` | Serves the chat page (with Agent Cards and configured models filled in), the styled 404 fallback page, and content-hash asset URLs. |
| `web/` | Chat, reset, and 404 page markup (`index.html`, `reset.html`, `not_found.html`), styles, and script. No framework or build step. |

## 💬 Agent CLI

To run everything at once, see [Quickstart](../quickstart.md#11-run-all-servers-at-once--use-the-web-ui). To run the CLI on its own, start the Bookings server (`9001`) and the Support server (`9002`) first. The Host discovers both at startup.

```bash
uv run python -B -m travel_a2a.host.cli "What bookings do I have?" --traveler aarav.mehta@example.com
```

The output shows the chosen skill and agent, then the reply. When a specialist asks for confirmation, type the answer at the `>` prompt. The CLI does not need the Host server.

## 🌐 A2A Server

The server discovers both specialists at startup, so start them first. Requests need the `A2A-Version: 1.0` header and a signed-in session cookie. The traveler comes from the session, so any `traveler_email` in the request metadata is ignored. Requests without a valid session get `401`.

| Outcome | Task state |
| --- | --- |
| Reply from a specialist, or out-of-scope reply | `TASK_STATE_COMPLETED` |
| Specialist is waiting for confirmation | `TASK_STATE_INPUT_REQUIRED` |
| Missing traveler, wrong traveler, or failed call | `TASK_STATE_FAILED` |

To answer a confirmation, send the next message with the `contextId` and `taskId` from the response.

### Address and Health

| Setting | Default | Purpose |
| --- | --- | --- |
| `HOST` | `127.0.0.1` | Address the server listens on. `0.0.0.0` accepts connections from other machines. |
| `PORT` | `8000` | Port the server listens on. |
| `PUBLIC_URL` | `http://127.0.0.1:<PORT>` | Address advertised in the Agent Card. |
| `RESET_TOKEN` | Not set | Token that enables `/reset` and `/reset/all`. Both are disabled without it. |

`GET /health` returns `{"status": "ok"}` while the server is running.

### Accounts and Sign-In

Travelers sign in with an email and password. Accounts are stored in `data/auth.db` locally, or in the `accounts` schema on Postgres. Passwords are hashed with scrypt, and the sign-in cookie's value is stored only as a SHA-256 hash.

| Setting | Default | Purpose |
| --- | --- | --- |
| `AARAV_PASSWORD`, `MAYA_PASSWORD` | Not set | Passwords for the demo accounts Aarav and Maya. Each account is created at startup if it does not exist. At least 8 characters. Unset means that account is not created. |
| `INVITE_CODE` | Not set | Required to create an account. Unset means sign-up is disabled. |

| Route | Purpose |
| --- | --- |
| `POST /auth/signup` | JSON `name`, `email`, `password`, `invite_code`. `201` with the account and a session cookie. `403` for a wrong code, `409` if the email is taken, `400` for invalid input. |
| `POST /auth/login` | JSON `email`, `password`. `200` with a session cookie, or `401` for a wrong email or password. |
| `POST /auth/logout` | Ends the session and clears the cookie. |
| `GET /auth/me` | The signed-in account, or `401`. |

- A session lasts 7 days. The cookie is `HttpOnly` and `SameSite=Lax`, and it is `Secure` when the request arrived over HTTPS.
- The A2A routes and `POST /message:stream` return `401` without a valid session. The health check, Agent Card, web page, and static files stay public.
- Each IP address can make 10 sign-in or sign-up attempts per minute. More return `429`. The count is kept in memory, so it resets when the server restarts.
- Passwords must be 8 to 256 characters. Email addresses are stored in lowercase.
- Sign-up does not send a verification email. Only the address format is checked.
- Changing a demo password in the environment does not change an existing account. Use `/reset/all` to recreate the demo accounts with the new passwords.

### Reset the Demo Data

Two token-protected routes reset the demo data. Both act on the database selected by `DB_BACKEND`, drop every conversation held by the Host, and need `RESET_TOKEN` in the `X-Reset-Token` header.

| Route | Clears | Keeps |
| --- | --- | --- |
| `POST /reset` | Bookings, support cases, recorded credits and refunds | Accounts and sessions. Signed-in users stay signed in. |
| `POST /reset/all` | Everything `/reset` clears, plus every account and session | Nothing. Aarav and Maya are recreated from `AARAV_PASSWORD` and `MAYA_PASSWORD`. Everyone else has to sign up again. |

Set `RESET_TOKEN` to a long random value, restart the server, then open `/reset` or `/reset/all` in a browser (enter the token in the field and pick an action) or call a route directly:

```bash
curl -X POST -H "X-Reset-Token: <RESET_TOKEN>" http://127.0.0.1:8000/reset/all
```

| Result | Response |
| --- | --- |
| Reset done | `200` with `{"status": "ok", "backend": "sqlite", "accounts": "kept"}` (or `"reset"`, and `postgres` on Postgres). `/reset/all` also lists `demo_accounts`. |
| `RESET_TOKEN` not set, or wrong token | `403`, nothing is changed |
| A demo password is set but too short | `500` naming the variable. Checked first, so nothing is changed. |
| Reset failed | `500`, with the cause in the server log. If Gemini is unreachable, nothing is changed. |

- Because the token is sent in the `X-Reset-Token` header rather than the URL, it is not saved in browser history or URL logs.
- Each reset calls Gemini to embed the support cases again.
- Saved conversation checkpoints are not deleted, but new chats do not use them. Reload the web page after a reset.

### Streaming

`POST /message:stream` sends live status updates as server-sent events. Each `TASK_STATE_WORKING` update carries one step in its metadata:

| `step` | Meaning | Extra metadata |
| --- | --- | --- |
| `routing` | The Host is choosing a skill. Skipped when a specialist is waiting for a reply. | None |
| `sent` | The message was sent to a specialist. | `agent`, `skill` |
| `hop_sent` | A specialist called another specialist over A2A (one hop). | `from_agent`, `agent`, `skill` |
| `hop_received` | The called specialist replied to the first specialist. | `from_agent`, `agent`, `skill` |
| `received` | The specialist replied. | `agent`, `skill` |

The last update carries the reply and the final task state.

## 🖥️ Web UI

Open `http://127.0.0.1:8000/` while the Host server is running. The page is an A2A client of `/message:stream`.

- **Sign-in:** sign in with an email and password, or create an account with an invite code. If the browser still has a valid session, a **Continue as** screen offers that account first. **Use another account** ends that session and shows the sign-in form. **Sign out** does the same from the chat.
- **Chat:** ask a question and answer confirmations with the Yes and No buttons.
- **Agent map:** drawn from the discovered Agent Cards. The circle with the thick, glowing outline shows where the request is now, and it returns through the Host to **You** with the reply. The page holds the Host's return step for about a second, because the real one takes only milliseconds. On a phone the map covers the chat while a request runs, and stays up briefly in amber when an agent needs a yes or no. The line from **You** to the Host always shows, because the page only talks to the Host. A line from the Host to an agent shows only while a request uses it, and fades out when the reply is back. The same goes for the line between Support and Bookings, which shows while Support asks Bookings for booking details. The agents stay on the map as the roster found at discovery. The outline shows each agent's result: green for done, amber for waiting on the traveler, and red for failed. An agent pulses while it works.
- **Agent details:** select a circle to see its Agent Card: address, protocol, framework, model, skills, and a link to the raw JSON. When the app is hosted, the address and link are hidden for the specialists, because visitors cannot reach them. The model comes from `models.json` and the framework is set in `web/app.js`, because Agent Cards list neither. **You** shows the signed-in traveler. Cards are read when the Host starts.
- **Steps:** each step with its model and the time it took. A call from Support to Bookings is indented under the Support step. A spinner marks the running step, a green check a finished one, an amber speech bubble a wait for the traveler, and a red cross a failure. Finished steps stay listed, with new ones below, until the next message. Hidden until the first message. On a phone the list shows under the map while a request runs. Models come from `models.json` when the server starts; the agents do not report them.

A switch fades the page between the light and dark themes, or changes it at once when reduced motion is on. The first visit follows the system setting, and the choice is saved in the browser.

Animations are reduced when the system is set to limit motion.

## 🗄️ Storage

Accounts and sign-in sessions are stored in `data/auth.db` (SQLite) or the `accounts` schema (Postgres). Conversations and tasks are kept in memory and are lost when the server restarts.

## ⚠️ Current Limits

- The Host picks one specialist per question. Support can look up bookings itself, but any other question that needs both agents goes to the best single skill.
- Follow-ups are routed with the last exchange only, and each specialist sees only its own part of the conversation. A follow-up that mixes both agents, such as "refund that booking", may need the details again.
- Sign-up does not verify the email address, and the sign-in rate limit is kept in memory for one server process.
- The web UI shows calls between agents. Other tool calls inside a specialist are not shown.

## 🛠️ Commands

```bash
uv run python -B -m travel_a2a.host.cli "<question>" --traveler <email>
uv run python -B -m travel_a2a.host.server
```
