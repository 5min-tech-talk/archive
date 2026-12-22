# [Weekly 5-min Tech Talk] Practical Architecture of AuthN/AuthZ and Token Security (Part 1)

| Field | Details |
| :--- | :--- |
| **Presenter** | Sujee Cho |
| **Date** | 2026-12-23 |
| **Keywords** | `AuthN/AuthZ`, `IDOR/BOLA`, `JWT`, `RTR`, `XSS/CSRF`, `HttpOnly Cookie`, `BFF`, `Argon2id` |

---

## 1. TL;DR
* Most real-world security incidents stem not from broken login flows (Authentication, AuthN), but from **missing authorization checks (AuthZ — IDOR/BOLA)** and **client-side token theft (XSS/CSRF)**.
* **JWT is Base64 encoding, not encryption.** Because purely stateless JWTs cannot support immediate forced logout or account suspension, production systems rely on hybrid patterns: **Short-lived Access Token + RTR (One-time Refresh Token) + Redis Blacklist (or BFF)**.
* For web SPAs, the standard approach is **`HttpOnly` Cookie (Refresh) + JS Memory (Access)** paired with a **Refresh Mutex/Queue** to prevent race conditions. For native mobile apps (Flutter), use OS hardware-backed secure storage (Keychain/Keystore).

---

## 2. Problem & Background
*"Once we implement the login API, isn't security basically done?"*

As a service grows to support multi-tenancy (multiple schools or organizations sharing infrastructure) and cross-platform clients (Web + Mobile), textbook login implementations expose critical vulnerabilities:

1. **Multi-Tenant Data Leaks (IDOR / BOLA):** Checking only whether a user is logged in (AuthN) while omitting ownership/tenant checks (AuthZ), allowing users to access another organization's data simply by incrementing an ID in the URL (OWASP API Security #1).
2. **JWT Misuse & Revocation Gaps:** Putting sensitive data in JWT payloads, or failing to invalidate active tokens when a user loses their device, changes their password, or gets banned.
3. **Client Storage Dilemmas:** Storing tokens in `localStorage` for convenience—making them trivial to steal via a single XSS vulnerability—or switching to cookies without proper CSRF/CORS configuration and concurrency handling, causing valid users to be randomly logged out.

---

## 3. Solution Architecture & Core Principles

### 3.1 AuthN vs. AuthZ & Multi-Tenant Isolation
* **Authentication (AuthN, `401 Unauthorized`):** *"Who are you?"* — Verifying identity.
* **Authorization (AuthZ, `403 Forbidden`):** *"Are you allowed to access this resource?"* — Verifying permissions.

| Model | Mechanism | Best Fit | Limitations |
| :--- | :--- | :--- | :--- |
| **RBAC** (Role-Based) | User → Role (`ADMIN`, `TEACHER`, `STUDENT`) → Permission | Standard B2B / EdTech role hierarchies | Hard to express fine-grained ownership (e.g., *"Teacher A can only view Class A's diaries"*) |
| **ABAC** (Attribute-Based) | Evaluates user, resource, and environment attributes (`user.dept == doc.dept`) | Complex conditional policies (time, IP, department) | Debugging and auditing become difficult as policies grow |
| **ReBAC** (Relationship-Based) | Graph relationships between users and resources (Google Zanzibar model) | Collaborative apps like Google Drive, Notion | Requires a dedicated authorization graph engine (SpiceDB, OpenFGA) |

**Multi-Tenant Defense-in-Depth:**
* Never blindly trust client-supplied `X-Tenant-ID` headers or raw object `id` parameters.
* Enforce tenant scoping at the ORM/QuerySet layer—e.g., **`filter(tenant_id=request.user.tenant_id, id=pk)`**—or enforce isolation at the database level using **PostgreSQL RLS (Row-Level Security)**.
* Return **`404 Not Found`** instead of `403 Forbidden` when a user probes a resource outside their tenant to prevent resource enumeration.

---

### 3.2 Encoding vs. Hashing vs. Encryption & Password Storage
| Concept | Reversible? | Secret Key? | Primary Purpose | Real-World Examples |
| :--- | :---: | :---: | :--- | :--- |
| **Encoding** | Yes (by anyone) | ❌ | Data transport & format compatibility | Base64 (**JWT Header/Payload**), URL encoding |
| **Hashing** | **No (One-way)** | ❌ (+Salt) | Integrity verification, password storage | SHA-256 (files/ETag), **Argon2id / bcrypt** (passwords) |
| **Encryption** | Yes (with key) | ✅ | Confidentiality (hiding data) | HTTPS (TLS), DB field encryption (AES-256-GCM) |

* **Why SHA-256 Must Not Be Used for Passwords:** SHA-256 is engineered to be **blazingly fast** for file integrity checks (billions of hashes per second on modern GPUs). If a DB is leaked, SHA-256 passwords can be brute-forced in minutes.
* **Password Hashing (Key Stretching & Memory-Hardness):** Use algorithms intentionally slowed to ~100–300ms per hash—**PBKDF2**, **bcrypt**, or **Argon2id (OWASP #1 recommendation)**, which also consumes significant RAM to neutralize GPU/ASIC cracking rigs.
* **Salt & Pepper:** Combine a unique per-user random **Salt** (stored with the hash to defeat rainbow tables) with an optional global **Pepper** (stored only in KMS/environment variables) for defense against raw DB dump leaks.

---

### 3.3 JWT Internals & Production Pitfalls
A JWT consists of `Header.Payload.Signature`. **Header and Payload are merely Base64URL-encoded**, meaning anyone can decode them in seconds. The signature guarantees *integrity* (no tampering), not *confidentiality*.

**4 Common JWT Vulnerabilities to Avoid:**
1. **Symmetric (`HS256`) vs. Asymmetric (`RS256` / `ES256` + JWKS):** In multi-service (MSA) architectures, `HS256` forces every service to share the same signing secret—compromising one minor service allows forging admin tokens. Use **asymmetric keys (`RS256`/`ES256`)** where only the Auth Server holds the private key and resource servers verify tokens using cached public keys from `/.well-known/jwks.json`.
2. **Algorithm Confusion & `alg: none`:** Attackers may alter the header to `alg: none` or switch `RS256` to `HS256` and sign the token using the server's *public key* as an HMAC secret. Never trust the token's `alg` header; **explicitly whitelist allowed algorithms in code** (e.g., `algorithms=["RS256"]`).
3. **Clock Skew:** Slight clock drift between distributed servers can reject freshly issued tokens. Configure a small verification **`leeway` (30s–2m)**.
4. **Payload Bloat:** Stuffing exhaustive permission lists into JWTs inflates header sizes, increasing network overhead and triggering `400 Bad Request` errors when exceeding Nginx's default header buffer (`4K`/`8K`). Keep payloads minimal (`sub`, `tenant_id`, `role`, `jti`).

---

### 3.4 Session vs. JWT Dilemma & Hybrid Patterns
| Aspect | Session (Stateful) | JWT (Stateless) |
| :--- | :--- | :--- |
| **State Storage** | Server Memory / Redis | Client (self-contained) |
| **Pros** | Instant forced logout & session revocation | Zero server state → easy horizontal scaling & MSA |
| **Cons** | Central store (Redis) becomes a bottleneck at scale | **Cannot be revoked before expiration once issued** |

**3 Pragmatic Production Solutions:**
1. **Short-lived Access Token (5–15m) + RTR (Refresh Token Rotation) + Reuse Detection:** Store Refresh Tokens in DB/Redis with a `family_id` as **single-use** tokens. Each refresh issues a new token and marks the old one `used=True`. If an already-used token is replayed, the server detects theft and immediately invalidates the entire `family_id`.
2. **Redis Blacklist ("95% Stateless + 5% Stateful"):** Verify JWT signatures statelessly by default, and only write a token's `jti` to Redis (with a TTL matching its remaining lifetime) upon explicit logout, password change, or ban.
3. **BFF (Backend For Frontend) Pattern:** Never expose JWTs to the browser at all. A lightweight BFF server communicates with the browser using traditional `HttpOnly` session cookies, while keeping OAuth/JWT tokens securely in Redis and attaching them only on server-to-server API calls.

---

### 3.5 Client Storage & XSS / CSRF Defense
* **XSS (Cross-Site Scripting):** Malicious JS executes on your page and steals tokens directly from `localStorage`.
* **CSRF (Cross-Site Request Forgery):** A malicious external site exploits the browser's automatic cookie attachment to trigger state-changing requests on behalf of a logged-in user.

| Storage | XSS Resistance | CSRF Resistance | Trade-offs |
| :--- | :---: | :---: | :--- |
| **`localStorage`** | ❌ (Readable via JS) | ✅ | Easiest to implement, but a single XSS compromises all tokens |
| **`HttpOnly Cookie`** | ✅ (Blocked from JS) | ⚠️ (Needs `SameSite`) | Strong default when paired with `HttpOnly; Secure; SameSite=Lax` |
| **JS Memory (State)** | ⚠️ (Relatively safer) | ✅ | Lost on page reload → cannot be used alone |

* **`SameSite` Cookie Attributes:**
  * `Strict`: Blocks cookies even on inbound links (e.g., from emails), hurting UX.
  * `Lax` (**Web Default**): Allows cookies on safe top-level GET navigations while blocking cross-site `POST` forms and `fetch` calls.
  * `None; Secure`: Required only when frontend and backend live on completely different root domains (Cross-Site). Requires explicit CSRF tokens or `Origin`/`Referer` validation. *(Note: `app.example.com` and `api.example.com` are Same-Site and work with `Lax`.)*

---

## 4. Practical Takeaways

### 4.1 Supporting Web (React / Flutter Web) + Mobile (Flutter) Simultaneously
* **Web (SPA):** Store **Refresh Token in an `HttpOnly; Secure; SameSite=Lax` cookie** and **Access Token in JS memory**. On page reload, silently refresh the Access Token via the cookie. *(Requires `Access-Control-Allow-Credentials: true` and an explicit Origin whitelist—never `*`.)*
* **Mobile (iOS/Android):** Native apps lack XSS/CSRF and cookie jars are unreliable. Store tokens in OS hardware-backed storage (**iOS Keychain / Android Keystore**) via `flutter_secure_storage`.
* **Backend Branching:** Inspect an `X-Client-Type: web | mobile` header on auth endpoints to return `Set-Cookie` for web and JSON body tokens for mobile.

### 4.2 Frontend Must-Have: Solving Refresh Token Race Conditions
* **The Bug:** An expired Access Token hits a dashboard that fires 5 parallel API requests → all 5 receive `401` → the HTTP interceptor fires 5 concurrent `/auth/refresh` calls → with **RTR** enabled, the 2nd request triggers *"Reused Token Detected!"* and forcibly logs out a legitimate user.
* **The Fix (Refresh Mutex / Singleton Promise):** Maintain a single in-flight `refreshPromise` in your interceptor. Only the first `401` initiates the refresh request; the remaining 4 `await` that same promise and retry with the newly issued Access Token.

### 4.3 Infrastructure & Network Layer (Nginx)
* **Rate Limiting:** Protect `/login`, password reset, and OTP endpoints with IP + account rate limits (`limit_req_zone` / Redis) to stop brute-force and credential stuffing.
* **Preventing Token Leaks in Logs:** Passing tokens in query strings (e.g., WebSocket `?token=...`) writes plaintext tokens into Nginx Access Logs. Use short-lived (10–30s) single-use ticket APIs or mask sensitive query parameters in log formats.

---

## 5. Glossary & FAQ

### Glossary
* **IDOR / BOLA (Broken Object Level Authorization):** A vulnerability where an authenticated user manipulates an object ID to access another user's or tenant's data.
* **RTR (Refresh Token Rotation):** Issuing a new single-use Refresh Token on every refresh and revoking the entire token family if a previously used token is replayed.
* **JWKS (JSON Web Key Set):** A standard endpoint (`/.well-known/jwks.json`) exposing public keys used to verify JWT signatures.

### FAQ
* **Q1. Does `HttpOnly` completely protect us from XSS?**
  * **A:** It prevents attackers from exfiltrating the raw token string via JS, but an XSS payload can still execute authenticated API calls directly from the victim's browser. `HttpOnly` must be paired with strict CSP (Content Security Policy) headers and proper output sanitization.
* **Q2. Does an early-stage startup need BFF and Redis Blacklists on day one?**
  * **A:** No. Starting with **Short-lived Access Tokens (15m) + DB-backed RTR + `HttpOnly` Cookies (Web) / Secure Storage (Mobile)** covers the vast majority of practical threats. Introduce Redis Blacklists or BFF incrementally as you scale to MSA or prepare for enterprise security audits.