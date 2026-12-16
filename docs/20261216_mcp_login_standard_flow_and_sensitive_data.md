# [Weekly 5-Min Tech Talk] MCP Login: The Standard Flow, and What a Sensitive-Data Service Must Add

<table>
  <tbody><tr><td><b>Presenter</b></td><td>Olivia Lee</td></tr></tbody>
  <tbody><tr><td><b>Date</b></td><td>2026-12-16</td></tr></tbody>
  <tbody><tr><td><b>Keywords</b></td><td>MCP, OAuth 2.1, PKCE, Authorization Server, Client ID Metadata Document, Dynamic Client Registration, Protected Resource Metadata</td></tr></tbody>
</table>

---

## TL;DR
- The four services I checked (Notion, Figma, GitHub, Atlassian) all default to **a remote MCP server with per-user OAuth sign-in**. The MCP spec points the same way: the MCP server only checks tokens, and an authorization server signs users in and issues the tokens.
- A service that already has its own login can **adopt this skeleton as is**. Its existing sign-in becomes the login step of the authorization server, as long as that step covers every way users can sign up.
- **A service where the person who approves the connection is not the person the data is about has to add policy on top.** OAuth consent is only the signed-in person's permission. A teacher connecting an AI tool to students' records is the example used here.

## Why This Topic
- Login is the first thing an MCP server has to get right, so I wanted to see how others do it before forming an opinion.
- Questions this note tries to answer: How do major services such as Notion and Figma handle MCP connection and login? Can a service where the approver is not the data owner reuse that approach as is? If not, what has to be added?
- The running example is a teacher and their students: a hypothetical service where teachers see summaries of the records of the students they teach.

## Core Concepts
- **MCP (Model Context Protocol):** A common standard that lets an AI app call an outside service's features as "tools". The service runs an MCP server, and MCP clients such as Claude or Cursor connect to it.
- **Local and remote servers:** A local server runs on your own machine and usually gets an API key from an environment variable. A remote server is hosted by the service itself and is reached at one URL. MCP's login rules (OAuth) apply only to remote (HTTP) servers.
- **Three OAuth roles:** The MCP client receives and uses tokens. The MCP server only checks tokens (it is the resource server). The authorization server signs the user in and issues tokens. It can live with the MCP server or somewhere else.
- **Client registration:** The authorization server has to know which app is asking for a token. There are three ways: register in advance, CIMD (the app publishes a JSON file about itself at an HTTPS address and uses that address as its `client_id`), or DCR (the app calls a registration API and gets a `client_id` on the spot).

In building terms, the MCP server is the door that checks a visitor badge, and the authorization server is the desk that checks your ID and hands out the badge. The door never makes badges.

## Deep Dive

### 1. [Flow] The standard login flow

![MCP login flow: the MCP server only checks tokens, and the authorization server signs users in and issues them](../assets/20261216_mcp_login_flow.svg)

The only step the user performs is step 5. The password is typed only into the authorization server's sign-in page. The AI client never sees it and only receives a token. The picture is simplified: it leaves out the request that fetches the metadata document and the client registration step.

The [current spec (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) sets three core rules.

- **Login starts with a 401.** In its 401 response, the MCP server uses the `WWW-Authenticate` header to point to a document (Protected Resource Metadata) that says where the authorization server is.
- **The client uses PKCE and the `resource` parameter.** PKCE makes an intercepted authorization code useless, and `resource` marks the token as "for this MCP server".
- **The MCP server accepts only tokens issued for itself.** It must not accept or pass along tokens meant for anything else.

### 2. [Comparison] How four major services do it

All four default to a remote server with per-user OAuth sign-in. Where they differ is which clients they let in.

| Service | Default login | Which clients are accepted | Besides OAuth | Permissions and tokens |
| :--- | :--- | :--- | :--- | :--- |
| [Notion](https://developers.notion.com/guides/mcp/build-mcp-client) `mcp.notion.com/mcp` | OAuth (authorization code + PKCE) | Open. Clients register themselves with CIMD or DCR | A separate [local open-source server](https://github.com/makenotion/notion-mcp-server) uses an integration token. It is no longer actively maintained, and Notion recommends the remote server | Tokens work only with Notion MCP, not the REST API. Access tokens last about 8 hours, and the refresh token is replaced on every use |
| [Figma](https://developers.figma.com/docs/figma-mcp-server/remote-server-installation) `mcp.figma.com/mcp` | OAuth | Only clients listed in the Figma MCP catalog. New clients join a waitlist | [No personal access tokens](https://forum.figma.com/ask-the-community-7/figma-s-mcp-product-57290) on the remote server (per forum answers). A separate local server runs inside the desktop app | [Government accounts use a separate endpoint](https://help.figma.com/hc/en-us/articles/39888612464151) |
| [GitHub](https://docs.github.com/en/copilot/how-tos/provide-context/use-mcp-in-your-ide/set-up-the-github-mcp-server) `api.githubcopilot.com/mcp/` | OAuth | Organizations can limit access with admin policies on scopes and apps | A personal access token (PAT) sent in a header | OAuth: only the scopes approved at sign-in. PAT: only the scopes granted to the token |
| [Atlassian](https://developer.atlassian.com/cloud/rovo-mcp/guides/authentication-and-authorization/) `mcp.atlassian.com/v2/mcp` | OAuth 2.1 | [Admins set which AI tools and domains may connect](https://support.atlassian.com/security-and-access-policies/docs/understand-atlassian-rovo-mcp-server/) | API tokens, only if the organization admin enables them | Either way, actions stay within the user's existing permissions |

- **Notion and Figma use the same OAuth and made opposite choices.** Notion lets any client register itself. Figma accepts only the clients it has picked.
- **Notion moved from a local server to a remote one for two reasons.** According to [Notion's engineering blog](https://www.notion.com/blog/notions-hosted-mcp-server-an-inside-look), setup was hard (create an integration, copy an API key), and tools that mapped the API one-to-one were awkward for agents. The remote server answers both with one-click OAuth and tools redesigned for agents.

### 3. [Summary] Where the spec has been heading

The spec has moved steadily in two directions. Login responsibility was taken out of the MCP server, and client registration is moving to CIMD, which needs no registration API.

| Spec version | Login-related change |
| :--- | :--- |
| [2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/client-registration) | DCR marked deprecated. New implementations are told to use CIMD. The [deprecated features list](https://modelcontextprotocol.io/specification/2026-07-28/deprecated) gives DCR's earliest removal as the first revision released on or after 2027-07-28 |
| [2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/changelog) | CIMD added. OpenID Connect Discovery support, and a flow for requesting permissions step by step |
| [2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18/changelog) | MCP servers classified as resource servers. Protected Resource Metadata tells clients where the authorization server is. The `resource` parameter became mandatory for clients |
| [2025-03-26](https://spec.modelcontextprotocol.io/specification/2025-03-26/changelog/) | A login framework based on OAuth 2.1 introduced. DCR recommended for registration |

## In Practice: When the Approver Is Not the Data Owner

This section is a design exercise on a hypothetical case. It does not describe a real system.

In the four services compared above, the person who approves the connection is, for the most part, the person who creates and uses that data. An OAuth consent screen confirms only the signed-in person's permission. **When the approver and the data owner are different people, that permission is not enough.**

**The case.** A service where teachers see summaries of the emotional records of the students in their classes. The teacher approves the AI connection, but the data that leaves belongs to the students. In a K-12 school, those students are minors. Any service where one person views another person's sensitive records, such as a counselor and a client, has the same structure.

The difference is one of degree. A Notion user can also connect documents written by teammates. It weighs more here because the records are sensitive and their owners may be minors.

So my judgment is this: use the standard protocol as is, and fill the gap this condition creates with policy on top.

### What carries over unchanged

| Item | Standard way | Why it carries over |
| :--- | :--- | :--- |
| Per-user login | OAuth 2.1 authorization code + PKCE | Results depend on who is connected, so each user needs their own token |
| Finding the authorization server | 401 → Protected Resource Metadata → authorization server metadata | This is the order clients follow to find the sign-in page |
| Client registration | CIMD first, DCR for compatibility | Claude supports both, and the spec has deprecated DCR |
| Tokens | Bound to the MCP server, short-lived, refresh token replaced on use | The same approach as Notion |
| Existing login | Used as the authorization server's login step | The spec does not say how the authorization server verifies the user, so the product's own sign-in does not need to change |

### What this condition adds

| What to add | Why it is needed | How (proposal) |
| :--- | :--- | :--- |
| Send less at the tool layer | The data owner never agreed to the connection | Return summaries, never the journal text. Offer an option to show IDs instead of names |
| Decide which accounts may connect | Students, the data owners, have accounts too, and [Claude is only for people 18 and over](https://support.claude.com/en/articles/15171100-age-assurance-on-claude) | Right after sign-in, the authorization server checks the role and allows or refuses the connection |
| Choose which clients to accept | Someone else's sensitive records should not flow to just any AI app | Keep an allowlist, as Figma does. With CIMD the `client_id` is a URL, so clients can be filtered by domain |
| An on/off switch per institution | One approver's decision sends out many people's records | Let a school admin decide whether the feature is used. Atlassian gives admins control over connections in the same spirit |
| Keep checking permissions | The approver's right to see the records depends on a relationship, such as teaching a class, and that relationship changes | Re-check current permissions on every call, even while the token is valid. Provide a list of connections, a way to disconnect, and an audit log. Notion also ends MCP connections when the password changes or the user logs out of all devices |

One example from education made a similar choice. A [community MCP server](https://github.com/vishalsachdev/canvas-mcp) for Canvas LMS separates student and educator tools, and has an option that replaces student identity fields with anonymous IDs before results reach the AI. It is not an official product, and it uses an API token, not OAuth.

### Other things to handle in the implementation

These come from how a service is built, not from the condition above.

- **If tools differ by role,** put the role into the token as a scope, and show only the tools that match it.
- **If the backend is split by country,** use one MCP address per country, or one address that asks for the region at sign-in. Claude uses only the first entry in the authorization server list, so "one address, several authorization servers" does not work. Claude's connector directory does let a listing offer a fixed set of URLs for users to choose from.
- **If users can sign up in several ways,** the sign-in step has to accept all of them. If the authorization server's login page only takes an ID and password, users who joined through a social login or a partner's single sign-on cannot connect.
- **If the authorization server supports only DCR,** it is on a deprecated path. It works with today's clients, but the spec now tells new implementations to use CIMD, so plan to support CIMD as well.

### Constraints when connecting to Claude

These are the places where [Claude's connector authentication docs](https://claude.com/docs/connectors/building/authentication) are stricter than the spec.

- Sign-in starts only on a 401 response. A `WWW-Authenticate` header on a 200 response is ignored.
- Only the first entry in `authorization_servers` is used.
- CIMD is used only when the authorization server metadata has both `client_id_metadata_document_supported: true` and `none` in `token_endpoint_auth_methods_supported`. If either is missing, Claude falls back to DCR.
- The callback address for web, desktop, and mobile is the single URL `https://claude.ai/api/mcp/auth_callback`. Claude Code uses a localhost callback.
- Getting a token with no user present (`client_credentials`) is not supported. A fixed key in a request header is in beta, and it is a shared organization key, so it cannot tell who is calling.

## Key Takeaways
- **OAuth consent is only the signed-in person's permission.** When the approver is not the data owner, policy and tool design have to fill the gap, for example by returning summaries and never the journal text.
- **"How do we solve login?" is two questions.** For the protocol, follow the standard and do not invent a new one. The policy (who may connect, and what may leave) is for the service to decide.
- **Two shortcuts around the standard are closed.** A shared organization key cannot tell users apart, and the spec forbids putting tokens in the URL.
- **Who to let in is decided by the nature of the service, not by the protocol.** With the same OAuth, Notion opened up and Figma closed. For a service that handles sensitive data, I think Figma's side fits better. That part is my opinion.

## Discussion
- How far must students and guardians be informed and asked for consent before their records flow to an AI service? In Korea, [Article 22-2 of the Personal Information Protection Act](https://elaw.klri.re.kr/kor_service/lawViewMultiContent.do?hseq=62389) requires a legal guardian's consent, and a check of that consent, when consent is needed to process the personal data of a child under 14. Other jurisdictions have their own rules.
- Should guardian and personal accounts use the same MCP server as teacher accounts, or a separate one?
- Should write tools be offered? If so, should they sit under a separate scope, with extra consent asked only when needed?
- By what criteria should clients other than Claude be accepted?
- Should the authorization server be built in-house, or should an existing product be used?

## Glossary
- **MCP client / MCP server:** The AI app that calls tools / the service-side server that provides them.
- **Authorization server:** The server that signs the user in and issues tokens.
- **Resource server:** The server that checks tokens and returns data. The MCP server plays this role.
- **PKCE:** A mechanism that lets only the app that started the login exchange the authorization code for a token.
- **CIMD (Client ID Metadata Document):** A registration method where the HTTPS address of a JSON document about the app is used as its `client_id`.
- **DCR (Dynamic Client Registration):** A method where the app calls a registration API to get a `client_id`. Deprecated in the 2026-07-28 spec.
- **Protected Resource Metadata:** The document in which an MCP server says "my authorization server is here" (RFC 9728).
- **Scope:** The range of permissions a token has been granted.
- **Refresh token rotation:** Replacing the refresh token with a new one every time it is used, and invalidating the old one.

## References
- [MCP Authorization spec (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
- [MCP Client Registration (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/client-registration)
- [MCP Deprecated Features (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/deprecated)
- MCP spec changelogs: [2025-03-26](https://spec.modelcontextprotocol.io/specification/2025-03-26/changelog/), [2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18/changelog), [2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/changelog)
- [Notion: Build an MCP client](https://developers.notion.com/guides/mcp/build-mcp-client)
- [Notion's hosted MCP server: an inside look](https://www.notion.com/blog/notions-hosted-mcp-server-an-inside-look)
- [makenotion/notion-mcp-server (local open-source server)](https://github.com/makenotion/notion-mcp-server)
- [Figma: Remote server installation](https://developers.figma.com/docs/figma-mcp-server/remote-server-installation)
- [Figma Help Center: MCP server setup (government endpoint, desktop server)](https://help.figma.com/hc/en-us/articles/39888612464151)
- Figma forum: [request for personal access token support](https://forum.figma.com/suggest-a-feature-11/support-for-pat-personal-access-token-based-auth-in-figma-remote-mcp-47465), [thread with an accepted Figmate answer](https://forum.figma.com/ask-the-community-7/figma-s-mcp-product-57290)
- [GitHub Docs: Set up the GitHub MCP server](https://docs.github.com/en/copilot/how-tos/provide-context/use-mcp-in-your-ide/set-up-the-github-mcp-server)
- Atlassian: [Authentication and authorization](https://developer.atlassian.com/cloud/rovo-mcp/guides/authentication-and-authorization/), [Configuring OAuth 2.1](https://support.atlassian.com/atlassian-rovo-mcp-server/docs/configuring-oauth-2-1), [Understand Atlassian MCP server](https://support.atlassian.com/security-and-access-policies/docs/understand-atlassian-rovo-mcp-server/)
- [Claude: Authentication for connectors](https://claude.com/docs/connectors/building/authentication)
- [Claude: Age assurance on Claude](https://support.claude.com/en/articles/15171100-age-assurance-on-claude)
- [canvas-mcp (community project)](https://github.com/vishalsachdev/canvas-mcp)
- [Korea's Personal Information Protection Act (KLRI bilingual text)](https://elaw.klri.re.kr/kor_service/lawViewMultiContent.do?hseq=62389)
