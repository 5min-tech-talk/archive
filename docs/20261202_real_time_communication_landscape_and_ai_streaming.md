# [Weekly 5-min Tech Talk] Real-Time Communication Landscape and AI Streaming

| Field | Details |
| :--- | :--- |
| **Presenter** | Sujee Cho |
| **Date** | 2026-12-02 |
| **Keywords** | `SSE`, `WebSocket`, `HTTP Polling`, `AI Streaming`, `TTFT`, `Redis Pub/Sub`, `Fan-out` |

---

## 1. TL;DR
* Moves beyond the "real-time = always WebSocket" mindset and establishes a practical baseline for choosing between **SSE, WebSocket, and Polling + CDN** based on **communication direction (unidirectional vs. bidirectional)** and **traffic scale**.
* Demonstrates why modern AI text streaming (e.g., ChatGPT) has adopted **SSE (Server-Sent Events)** as the de facto standard over WebSocket, backed by a **3-way side-by-side comparison demo (HTTP vs. SSE vs. WebSocket)** and browser DevTools Network inspection.
* Covers the **Redis Pub/Sub relay architecture** for real-time comments and chat in load-balanced multi-server environments, along with scale-based optimization strategies to mitigate $O(N \times M)$ fan-out bottlenecks.

---

## 2. Problem & Background
* **Over-Engineering (WebSocket Everywhere):** Introducing heavy bidirectional WebSockets for features that only require unidirectional server-to-client streaming—such as notifications or AI text generation—adds unnecessary overhead, including authentication workarounds, firewall/proxy issues, and stateful server scaling costs.
* **High Perceived Latency with Standard HTTP:** Using a standard `HTTP POST` for tasks that take several seconds (like LLM generation) forces users to stare at a loading spinner until the entire response completes, significantly increasing drop-off rates.
* **Disconnected Multi-Server Environments:** In production behind a load balancer, multiple server instances handle traffic independently. A message or comment posted by User A (on Server 1) cannot be directly pushed to User B (on Server 2).
* **Fan-out & Rendering Collapse at Scale:** When tens of thousands of users view a viral post while dozens of comments arrive every second, naive real-time push triggers $O(N \times M)$ message fan-out, simultaneously overwhelming backend CPU/network and freezing the frontend main thread.

---

## 3. Solution & Architecture

### 3-1. Real-Time Communication Landscape (Comparison)

| Technology | Direction | Underlying Protocol | Key Advantages | Limitations | Typical Use Cases |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Short Polling** | Unidirectional (Req-Res) | HTTP | Simplest to implement (`setInterval`) | Wasted requests & bandwidth when idle | Low-traffic admin panels, **massive traffic combined with CDN caching** |
| **Long Polling** | Unidirectional (Delayed Res) | HTTP | Holds response until data arrives; fewer empty responses | Reconnection overhead after every response | Legacy browser-compatible notifications |
| **SSE** | **Unidirectional** (Server → Client) | HTTP/1.1, **HTTP/2 & 3** | Reuses standard HTTP infra & auth; built-in auto-reconnect | Text (UTF-8) focused; no client→server channel | **LLM text streaming**, notifications, stock tickers, dashboards |
| **WebSocket** | **Bidirectional** (Full-duplex) | TCP (HTTP Upgrade) | Low-latency bidirectional text & binary frames | Stateful scaling complexity; manual reconnect & heartbeat | **Real-time chat (Slack/Discord)**, collaborative editing, multiplayer games |
| **WebTransport** | **Bidirectional** (Multiplexed) | **HTTP/3 (QUIC / UDP)** | Eliminates TCP HOL Blocking; supports reliable/unreliable streams | Early adoption phase across browsers/infra | Ultra-low-latency cloud gaming, next-gen streaming |
| **WebRTC** | **Bidirectional** (P2P / Media) | UDP-based | P2P offloading; ultra-low-latency audio/video | High infra complexity (Signaling, STUN/TURN) | Video conferencing (Zoom/Meet), **real-time voice AI** |

### 3-2. Why Does AI Text Streaming Use SSE Instead of WebSocket?
1. **Exact Match for Communication Pattern:** A user sends a single prompt (`POST`) and the AI streams tokens sequentially back. This is a classic **unidirectional stream**, making a full-duplex pipe unnecessary.
2. **Seamless Reuse of HTTP Infrastructure & Auth:** WebSocket requires upgrading to `101 Switching Protocols`, which often conflicts with corporate firewalls, proxies, and API gateways. Moreover, the browser's `WebSocket` API does not support custom `Authorization` headers. SSE is simply a standard **HTTP `200 OK` response** with `Content-Type: text/event-stream`, working seamlessly with existing JWT middleware and HTTP infrastructure.
3. **Connection Limit Resolved by HTTP/2 & HTTP/3:** Under HTTP/1.1, SSE suffered from the 6-connections-per-domain browser limit. With HTTP/2 and HTTP/3 multiplexing, hundreds of SSE streams can share a single TCP connection.
4. **Lower Scaling Overhead:** WebSocket keeps connections alive even after a response finishes (Stateful), complicating deployments and autoscaling. AI SSE streams close cleanly upon receiving a `[DONE]` signal, making server lifecycle management much simpler.

> **Exceptions (When WebSocket / WebRTC Is Still Essential):**
> * **Real-Time Voice & Multimodal AI (e.g., OpenAI Realtime API, Gemini Live):** Requires bidirectional audio streaming and mid-sentence interruptions (barge-in), where WebSocket or WebRTC is mandatory.
> * **Feature-Rich Real-Time Chat:** Applications like Slack or Discord constantly exchange sub-second bidirectional events ("typing...", read receipts, online presence), where WebSocket remains the standard.

### 3-3. Multi-Server Architecture for Production Chat & Live Comments
Rather than routing everything through WebSocket, production systems commonly combine **Logical Channels + Redis Pub/Sub + a Hybrid (`HTTP POST` + `SSE/WS`) Pattern**.

* **Logical Channels (On-Demand Subscription):** Having 1 million posts does not mean maintaining 1 million rooms. A channel (`post:9876`) is created in memory only when a user opens that post, and is immediately cleaned up when the viewer count drops to zero.
* **Hybrid Pattern (`POST` + `SSE/WS`):**
  * **Write (Client → Server):** Standard `HTTP POST` (cleaner handling for file uploads, auth, retries, and idempotency).
  * **Read (Server → Client):** Dedicated real-time push via `SSE` (live comments, 1:1 support chat) or `WebSocket` (multi-user feature-rich chat).
* **Redis Pub/Sub Relay Flow:**
  1. Server 1 (User A) and Server 2 (User B) both `SUBSCRIBE` to the `post:9876` channel in Redis.
  2. When User A submits a comment via `HTTP POST`, any load-balanced instance (e.g., Server 3) persists it to the DB and calls `PUBLISH` on `post:9876`.
  3. Redis immediately broadcasts the message to Server 1 and Server 2, which push it down to their connected clients.

![Multi-Server Redis Pub/Sub Architecture](../assets/20261202_redis_pubsub_architecture.png)

---

## 4. Practical Takeaway

### 4-1. Optimization Baseline by Traffic Scale
Holding open connections in async servers (FastAPI, Node.js, Go) is relatively cheap—typically **10–50 KB per connection** (10,000 connections ≈ 100–500 MB). The real bottleneck is **message fan-out ($O(N \times M)$)**. If 10,000 users ($N$) watch a post receiving 50 comments/sec ($M$), the server must handle **500,000 socket writes and serializations per second**.

| Concurrent Scale | Bottleneck Level | Recommended Architecture & Optimization |
| :--- | :--- | :--- |
| **~5,000** (Standard) | Low | Basic `POST + SSE/WS` is sufficient; avoid premature optimization |
| **5,000 – 50,000** (Medium) | Watch CPU & Network | Multi-server + **Redis Local Fan-out** (1 Redis sub per server, in-memory broadcast) + Frontend **Lazy Connect (`IntersectionObserver`)** & **Batch Rendering (200–300ms)** |
| **50,000+ & Burst** (Large) | **Server & Browser Collapse** | Abandon real-time push → Switch to **2–3s Short Polling + CDN Caching** (1 cached CDN response absorbs hundreds of thousands of requests) |

### 4-2. Frontend Checklist for AI SSE Implementation
Because the native `EventSource` API only supports `GET` requests and cannot attach custom `Authorization` headers, production AI UIs use **`fetch` + `ReadableStream`**.
* **Prevent UTF-8 Corruption:** Always pass `{ stream: true }` to `decoder.decode(value, { stream: true })` so multi-byte characters (e.g., Korean, emojis) split across chunk boundaries do not break.
* **Buffer Event Boundaries:** Network chunks rarely align cleanly with `data: ...\n\n`. Accumulate text in a `buffer`, split by `\n\n`, and keep the trailing incomplete fragment (`events.pop()`) for the next chunk.
* **Stream Cancellation:** Pass an `AbortController` `signal` to `fetch` so clicking "Stop" immediately terminates the HTTP stream and halts backend token generation.

### 4-3. Reverse Proxy (Nginx) Buffering Pitfall
Placing SSE behind Nginx or an ALB often causes responses to be buffered and delivered all at once instead of streaming. Add `X-Accel-Buffering: no` to the backend response headers or configure Nginx as follows:

```nginx
location /chat-sse {
    proxy_pass http://backend;
    proxy_buffering off;        # Disable streaming buffering (critical)
    proxy_cache off;
    proxy_read_timeout 3600s;   # Prevent default 60s timeout disconnects
}
```

---

## 5. Glossary & FAQ

### Glossary
* **TTFT (Time To First Token):** The latency from when a user submits a prompt until the first generated token appears on screen—the primary UX metric for AI streaming.
* **Fan-out:** Broadcasting a single event (e.g., 1 new comment) to $N$ subscribed clients.
* **HOL Blocking (Head-of-Line Blocking):** A TCP bottleneck where a single lost packet stalls all subsequent packets in the stream. Resolved by QUIC (UDP)-based HTTP/3 and WebTransport.
* **Batch Rendering:** A frontend optimization that queues rapid incoming messages and flushes DOM updates in batches every 200–300ms to prevent main-thread jank.

### FAQ
* **Q1. If a platform has 1 million posts, does it need to maintain 1 million channels for live comments?**
  * **A:** No. Channels are logical string keys (`post:9876`), not permanent rooms. They exist in memory only while at least one user is actively viewing the post and are garbage-collected as soon as everyone leaves.
* **Q2. Are production chat apps replacing WebSocket with SSE entirely?**
  * **A:** No. Feature-rich multi-user chat apps (Slack, Discord) with typing indicators, read receipts, and presence still rely on `HTTP POST + WebSocket`. However, lighter 1:1 support chats and AI chatbots increasingly adopt `POST + SSE` to reduce infrastructure complexity.
* **Q3. How is automatic reconnection handled when a connection drops?**
  * **A:** Native `GET`-based `EventSource` supports automatic reconnection and `Last-Event-ID` out of the box. For `WebSocket` or `fetch`-based SSE, clients must implement exponential backoff reconnection and heartbeats (Ping/Pong), or use libraries like `@microsoft/fetch-event-source`.

---

## 6. References
* [MDN Web Docs — Using Server-Sent Events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events)
* [MDN Web Docs — Using Readable Streams (Fetch Streaming)](https://developer.mozilla.org/en-US/docs/Web/API/Streams_API/Using_readable_streams)
* [MDN Web Docs — The WebSocket API](https://developer.mozilla.org/en-US/docs/Web/API/WebSockets_API)
* [Redis Docs — Redis Pub/Sub](https://redis.io/docs/latest/develop/pubsub/)
* [OpenAI API Reference — Streaming Responses](https://platform.openai.com/docs/api-reference/streaming)

### Runnable Examples

* [AI SSE DEMO](../examples/20261202_ai_sse_demo.py) – compares HTTP POST, SSE, and WebSocket for AI streaming with identical token generation speed.