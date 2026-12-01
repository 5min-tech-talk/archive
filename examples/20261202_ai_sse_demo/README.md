# AI Streaming Comparison Demo (HTTP vs. SSE vs. WebSocket)

A side-by-side demo comparing **standard HTTP POST, SSE (Server-Sent Events), and WebSocket** in terms of **TTFT (Time To First Token)** and network connection behavior under identical AI response generation times (`0.06s` per token).

## Architecture Overview

```text
Browser (index.html)
  ├── GET  /                                        ──▶ FastAPI + Uvicorn (server.py)
  │     ◀── 200 OK (index.html)
  │
  ├── POST /chat-sync  (Authorization: Bearer ...)  ──▶ FastAPI + Uvicorn (server.py)
  │     ◀── 200 OK (application/json, waits until all tokens finish, then closes)
  │
  ├── POST /chat-sse   (Authorization: Bearer ...)  ──▶ FastAPI + Uvicorn (server.py)
  │     ◀── 200 OK (text/event-stream, streams tokens, closes cleanly on [DONE])
  │
  └── WS   /ws?token=... (Query param auth)         ──▶ FastAPI + Uvicorn (server.py)
        ◀── 101 Switching Protocols (streams JSON frames, stays open / Stateful)
```

* `server.py`: Single FastAPI app serving the UI and all three endpoints (`/chat-sync`, `/chat-sse`, `/ws`) with identical simulated token latency (`TOKEN_DELAY = 0.06`).
* `index.html`: Vanilla JS client sending all three requests in parallel (`fetch`, `fetch` + `ReadableStream`, and `WebSocket`) and measuring TTFT, total latency, and connection state.
* `requirements.txt`: Python dependencies (`fastapi`, `uvicorn`, `websockets`).

## How to Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn server:app --reload
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser (with DevTools Network tab open to inspect headers and connection lifecycles).

## Key Verification Points

1. **UX Difference (On-screen Metrics)**
   * Total generation time is identical across all three (`~4–5s`), but **TTFT (Time To First Token)** drops from `~4.5s` (HTTP POST) to `0.01–0.06s` (SSE & WebSocket).
2. **Infra & Architecture Difference (DevTools Network Tab)**
   * **HTTP POST (`/chat-sync`):** Returns `200 OK`, uses the standard `Authorization: Bearer ...` header, blocks until completion, and closes the connection.
   * **SSE (`/chat-sse`):** Returns `200 OK` (`Content-Type: text/event-stream`), uses the standard `Authorization: Bearer ...` header, streams tokens incrementally, and closes cleanly upon receiving `[DONE]`.
   * **WebSocket (`/ws?token=...`):** Upgrades with `101 Switching Protocols`, exposes the token in the query string due to browser header limitations, and **remains open (Stateful) even after the response finishes**.