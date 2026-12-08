# [Weekly 5-Min Tech Talk] Certificates and HTTPS: What the Padlock Actually Proves

<table>
  <tbody><tr><td><b>Presenter</b></td><td>Olivia Lee</td></tr></tbody>
  <tbody><tr><td><b>Date</b></td><td>2026-12-09</td></tr></tbody>
  <tbody><tr><td><b>Keywords</b></td><td>HTTPS, TLS, Certificate, Chain of Trust, Private Key, Let's Encrypt, Certbot, HSTS, Revocation</td></tr></tbody>
  <tbody><tr><td><b>Series</b></td><td>Web Deployment, Deep Dives — 2 of 3 (follows Parts 1–2)</td></tr></tbody>
</table>

---

## TL;DR
Does a padlock icon mean a site is safe? Not quite.
**A certificate protects the road and confirms the destination. It does not protect what's inside the building.** HTTPS stops eavesdropping, tampering, and fake servers. It can't stop a hacked server or a phishing site with a look-alike name.
This note covers what's inside a certificate, how browsers decide to trust it, how to issue and run one, and what happens when something breaks.

## Why This Topic
- Parts 1–3 were about *how a request gets connected* to my code. This part is about *how we can trust that connection*.
- In Part 1, one `certbot` command gave my site a padlock. This note unpacks what that one line proves, and what it doesn't.
- Questions this note tries to answer: Who vouches for the stamp? Why are `fullchain.pem` and `cert.pem` separate files? If I'm behind a proxy, do I still need a certificate on the server?

## Core Concepts
- **HTTPS and TLS:** HTTPS is HTTP sent over an encrypted connection. TLS is the protocol that sets up that connection. SSL is the older protocol that TLS replaced. Only TLS is used today, but people still say "SSL" out of habit.
- **Certificate:** The server's ID card. It holds the domain name, a public key, an expiry date, and the issuer's signature. The server shows it to the visitor, not the other way around.
- **Public key and private key:** A matching pair. The public key sits inside the certificate for anyone to see. The private key never leaves the server.
- **Certificate Authority (CA):** The office that checks who owns a domain and signs the certificate. Let's Encrypt is a free one.
- **Chain of trust:** The browser doesn't know my certificate directly. It follows the signatures upward and checks that they end at a root CA it already trusts.

If a server is a building, the certificate is the building's ID card, the CA's signature is the official stamp on it, and the private key is a key kept inside the building.

## Deep Dive

### 1. [Anatomy] What HTTPS protects

| Protection | Meaning | Without it |
| :--- | :--- | :--- |
| No eavesdropping (confidentiality) | Nobody on the road can read the content | Someone on the same Wi-Fi reads your password |
| No tampering (integrity) | Nobody on the road can change the content | Ads or malicious code get injected into the page |
| No fakes (authentication) | The server really belongs to that domain | You type your login into a fake server |

The certificate handles the third row. Encryption without an identity check only means you're talking safely to a possible impostor, so the two always come together.

### 2. [Anatomy] What's inside a certificate, and how the stamp is trusted

One certificate contains the following.

| Field | Content |
| :--- | :--- |
| Subject / SAN | The domain names this certificate is valid for |
| Public key | The key that pairs with the server's private key |
| Validity | Start date and expiry date |
| Issuer | The CA that signed this certificate |
| Signature | The CA's stamp over everything above. Change one character and verification fails |

The browser doesn't trust the stamp in one step. It follows the signatures upward.

```text
Root CA certificate          Shipped with the browser / OS (where trust starts)
   └─ signs ─▶ Intermediate CA certificate     The server has to send this along
                  └─ signs ─▶ My domain's certificate
```

- A **root CA** keeps its private key offline, and an **intermediate CA** does the day-to-day signing. If an intermediate is compromised, the root is still safe.
- The server must send my certificate **together with** the intermediate certificate. That's why Certbot creates several files.

| File (`/etc/letsencrypt/live/<domain>/`) | Content | Used for |
| :--- | :--- | :--- |
| `privkey.pem` | Private key | nginx `ssl_certificate_key`. Never share it |
| `cert.pem` | My domain's certificate only | Rarely used on its own |
| `chain.pem` | Intermediate certificate only | |
| `fullchain.pem` | My certificate + intermediate | The file to put in nginx `ssl_certificate` |

With only `cert.pem`, the site works in some browsers and fails with "untrusted certificate" on other devices, because the intermediate is missing.

### 3. [Flow] TLS handshake: what happens at the start of a connection

Below is a simplified flow of TLS 1.3, the current standard.

```text
Browser                                              Server
   │── ① Hello, I want example.com ───────────────────▶│   (supported ciphers, key-exchange material)
   │◀─ ② Hello, here is my certificate + signature ────│   (certificate chain, signature made with the private key)
   │   ③ Verify the certificate (domain, dates, chain)  │
   │◀──── ④ Both sides compute the same session key ──▶│
   │◀════ ⑤ Everything after this is encrypted ════════▶│
```

1. The browser says which domain it wants (SNI). This is how nginx can pick the right certificate when one server hosts several domains.
2. The server sends its certificate chain and **signs with its private key** to prove it owns that certificate. A fake server that only copied the certificate can't produce this signature.
3. The browser checks the domain, the validity dates, and the chain of trust. If any check fails, it shows a warning page.
4. Both sides create a **session key** through a key exchange. A new one is made for each connection.
5. The actual data is encrypted with the session key.

A common misunderstanding: the public key in the certificate does not encrypt all the data. The key pair is used for **proving identity**, and a fresh session key encrypts the data. In TLS 1.3, this means that recorded traffic from the past can't be decrypted even if the private key leaks later (forward secrecy). In TLS 1.2, this depends on the key-exchange method.

### 4. [Flow] From issuance to renewal

```text
Certbot ──request──▶ Let's Encrypt ──ownership check──▶ my server or DNS
   ▲                        │
   └──signed certificate────┘        then: nginx serves it on 443, Certbot renews it
```

1. **Request:** Certbot asks Let's Encrypt for a certificate for my domain.
2. **Ownership check:** Let's Encrypt tests whether I really control the domain. There are two common methods, compared below.
3. **Issue:** Once the check passes, Let's Encrypt signs the certificate. The private key is created on the server and stays there.
4. **Install:** Certbot adds port 443 and the certificate paths to the nginx config.
5. **Renew:** Certificates expire quickly, so Certbot renews them automatically before they run out.

**[Comparison] Ownership check methods**

| | HTTP-01 | DNS-01 |
| :--- | :--- | :--- |
| How it checks | Connects to the domain on port 80 and looks for a file Certbot placed there | Looks for a specific TXT record in the domain's DNS |
| What it needs | DNS points to the server, and port 80 is open to the internet | Permission to edit DNS (a DNS provider API, if you want it automated) |
| Wildcards | No | Yes |
| Good fit | A few domains on one server | Wildcards, or servers that can't open port 80 |

Common reasons HTTP-01 fails: DNS doesn't point to the server yet, or a firewall blocks port 80.

### 5. [Comparison] Types of certificates

**By domain coverage**

| Type | Example | Notes |
| :--- | :--- | :--- |
| Single domain | `example.com` | The simplest |
| Multi-domain (SAN) | `example.com`, `admin.example.com` | Several names on one certificate. `certbot -d a -d b` |
| Wildcard | `*.example.com` | All subdomains, one level deep only (`a.b.example.com` is not covered). Needs DNS-01 |

A wildcard is convenient, but one private key then stands for every subdomain. If it leaks, the damage is wider.

**By validation level**

| Level | What is checked | Notes |
| :--- | :--- | :--- |
| DV | Domain ownership | Let's Encrypt. Issued automatically |
| OV | Domain + the organization | Paid. Involves paperwork |
| EV | Stricter organization checks | Paid. Browsers now show it almost the same as DV |

All three give the same encryption strength. The difference is how much was checked about who you are.

### 6. [Anatomy] A gap on the way to HTTPS: redirects and HSTS

If a user types just `example.com`, the first request may go out as `http://`. That one request is not encrypted.

| Mechanism | What it does | Limit |
| :--- | :--- | :--- |
| 80 → 443 redirect | Sends http requests to https | The first request is still plain text. Someone in the middle can remove the redirect |
| HSTS header | Tells the browser "from now on, use only https for this domain" | The browser has to visit over https once to learn it |
| HSTS preload | Puts the domain on a list built into browsers | Hard to undo. Every subdomain must support https |

With HSTS on, users can't click through the warning when a certificate expires. Turn it on once automatic renewal is reliable.

### 7. [Anatomy] Certificates behind a proxy

With a proxy (CDN) in front, the connection splits into **two segments**, and each has its own certificate.

```text
Visitor ══ segment 1 ══▶ Proxy ══ segment 2 ══▶ My server
        (the proxy's certificate)      (my server's certificate)
```

The padlock the visitor sees only describes segment 1. With Cloudflare, these modes decide what happens on segment 2.

| Mode | Segment 2 | Server certificate |
| :--- | :--- | :--- |
| Flexible | Plain HTTP | Not needed. The padlock shows, but only half the path is encrypted |
| Full | Encrypted | Needed, but not verified (self-signed passes) |
| Full (strict) | Encrypted + verified | A valid certificate is required. Recommended |

"We use a proxy, so the server doesn't need a certificate" is only true in Flexible mode, and in that case traffic between the proxy and the server is exposed.

### 8. [Comparison] When things go wrong

| Situation | In building terms | What happens | What to do |
| :--- | :--- | :--- | :--- |
| DNS poisoning | The map app sends you to a fake building | Over https, the fake has no stamped ID card, so the browser shows a warning. If the first visit is over http and there is no HSTS, the user can reach the fake with no warning | Don't click through warnings; use HSTS |
| Private key leak | The fake building has the real key | If the attacker can also intercept traffic, visitors can't tell the difference. The worst case from a certificate's point of view | Reissue with a new key, revoke the old certificate, close the leak |
| Mis-issued certificate | Someone got an ID card in my building's name | A valid fake certificate exists | Monitor CT logs; set a CAA record |
| Expiry | The ID card is out of date | The browser shows a warning page. With HSTS, users can't click through it | Automatic renewal + expiry alerts |
| Server break-in or phishing | A thief inside the building, or a building with a similar name | The certificate is valid, so the padlock still shows | Server security and checking the URL are separate jobs |

**Why revocation isn't perfect**

- Revoking a certificate only helps if browsers find out. They used to either download a revocation list (CRL) or ask the CA about one certificate at a time (OCSP).
- OCSP exposed browsing activity to the CA, and many browsers simply let the connection through when no answer came back. Let's Encrypt ended OCSP in 2025 and now provides CRLs only.
- Because revocation checking is imperfect, the industry is **shortening certificate lifetimes** instead, so a leaked key stays useful for less time. Let's Encrypt certificates last 90 days by default, and the maximum goes down to 45 days by February 2028.

**Certificate Transparency (CT) logs**

- Certificates issued by public CAs are recorded in append-only logs that anyone can read. Major browsers such as Chrome, Safari, and Firefox reject certificates that carry no proof of being logged.
- This means I can look up every certificate issued for my domain. One I don't recognize is a sign of trouble.
- There's a side effect: if I get a certificate for something like `internal-admin.example.com`, that name becomes public.

## In Practice

**Issue a certificate and connect it to nginx**
```bash
sudo certbot --nginx -d example.com -d admin.example.com
```

**The core of an nginx config for HTTPS** (simplified for explanation; what Certbot actually writes looks different)
```nginx
server {
    listen 80;
    server_name example.com;
    return 301 https://$host$request_uri;          # http → https
}

server {
    listen 443 ssl;
    server_name example.com;

    ssl_certificate     /etc/letsencrypt/live/example.com/fullchain.pem;   # my certificate + intermediate
    ssl_certificate_key /etc/letsencrypt/live/example.com/privkey.pem;     # private key

    add_header Strict-Transport-Security "max-age=31536000" always;        # HSTS (added by hand)

    location / {
        proxy_pass http://127.0.0.1:3000;
    }
}
```

**Check automatic renewal**
```bash
sudo certbot renew --dry-run          # rehearse a renewal
sudo certbot certificates             # domains and expiry dates
systemctl list-timers | grep certbot  # is a renewal timer scheduled?
```
- Whether renewal runs from a systemd timer or cron depends on how Certbot was installed.

**Look at the certificate a site presents**
```bash
# Subject, issuer, dates, and domain names of my certificate
openssl s_client -connect example.com:443 -servername example.com </dev/null 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates -ext subjectAltName

# The full chain the server sends (check that the intermediate comes with it)
openssl s_client -connect example.com:443 -servername example.com -showcerts </dev/null
```

**Issue a wildcard (DNS-01)**
```bash
sudo certbot certonly --manual --preferred-challenges dns -d "*.example.com" -d example.com
# Add the _acme-challenge TXT record when prompted. For automatic renewal, use a plugin for your DNS provider
```

**Check private key file permissions**
```bash
sudo ls -l /etc/letsencrypt/archive/example.com/   # privkey*.pem should be readable by root only
```

**If the private key leaks**
- Reissue the certificate with a new key, and revoke the old one (`certbot revoke`, with the reason `keycompromise`).
- Caution: if you delete the certificate files while revoking, nginx may fail to start because its config still points to them. Check the Certbot docs for the right order and options before you do it.

**Look up every certificate issued for a domain (CT logs)**
- `https://crt.sh/?q=example.com`

**Use https in local development**
```bash
mkcert -install            # create a local CA trusted only by this computer
mkcert localhost 127.0.0.1 # create a certificate and key for localhost
```
- Public CAs don't issue certificates for `localhost`. For local work, you create a CA that only your own computer trusts.

## Key Takeaways
- **SSL/TLS and a certificate are different things.** TLS is the encryption protocol. The certificate is the server's ID card.
- **The certificate checks the server, not the user.** The server proves itself to the visitor.
- **A padlock doesn't mean "safe site."** It means the road and the destination were verified. A phishing site can get a valid certificate for its own domain.
- **The public key doesn't encrypt the data.** The key pair proves identity, and a session key made for each connection encrypts the data.
- **Put `fullchain.pem` in nginx.** A missing intermediate breaks only some devices, which makes it hard to track down.
- **A server behind a proxy still needs a certificate.** The padlock the visitor sees only covers the path to the proxy.
- **Issuing a certificate is not a one-time job.** Lifetimes keep getting shorter, and when renewal stops, the site stops. Set up automatic renewal together with expiry alerts.
- **Guard the private key.** Don't commit it to a repo, don't send it over chat or email, and keep the file readable only by root.
- **HTTPS doesn't protect the server itself.** What happens inside the server is outside the certificate's scope.

## Discussion
- Would we notice if automatic renewal failed on one of our servers? Do we have an expiry alert?
- Which mode are our proxied domains set to? Is the traffic between the proxy and our server encrypted too?
- Who can read the private key files on our servers today?
- As subdomains grow, is one wildcard better, or a certificate per domain?
- Are there places where both sides should prove themselves with certificates (mTLS), such as server-to-server calls?

## Glossary
- **TLS handshake:** The first exchange in a connection, where the server presents its certificate and both sides agree on a session key.
- **SNI:** The domain name sent in the first handshake message. It lets one IP serve certificates for several domains.
- **Root CA / Intermediate CA:** The CA where trust starts / the CA that does everyday signing on the root's behalf.
- **SAN:** The list of domain names a certificate is valid for.
- **ACME:** The protocol Certbot and Let's Encrypt use to automate issuance and renewal.
- **HSTS:** A response header that tells the browser to use only https for a domain.
- **CRL / OCSP:** Two ways to publish revoked certificates: a downloadable list / a per-certificate lookup.
- **CT log:** A public log where issued certificates are recorded.
- **CAA record:** A DNS record that names which CAs may issue certificates for a domain.
- **mTLS:** TLS where the connecting side also proves itself with a certificate.
- **Forward secrecy:** The property that past traffic can't be decrypted even if the private key leaks later.

## References
- [Let's Encrypt — How It Works](https://letsencrypt.org/how-it-works/)
- [Let's Encrypt — Challenge Types](https://letsencrypt.org/docs/challenge-types/)
- [Let's Encrypt — Certificate Lifetime Rationale and Plans](https://letsencrypt.org/docs/cert-lifetimes/)
- [Let's Encrypt — Ending OCSP Support in 2025](https://letsencrypt.org/2024/12/05/ending-ocsp/)
- [Certbot — User Guide](https://eff-certbot.readthedocs.io/en/stable/using.html)
- [Cloudflare — SSL/TLS Encryption Modes](https://developers.cloudflare.com/ssl/origin-configuration/ssl-modes/)
- [MDN — Transport Layer Security](https://developer.mozilla.org/en-US/docs/Web/Security/Transport_Layer_Security)
- [MDN — Strict-Transport-Security](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Strict-Transport-Security)
- [MDN — Certificate Transparency](https://developer.mozilla.org/docs/Web/Security/Defenses/Certificate_Transparency)
- [HSTS Preload List](https://hstspreload.org/)
- [Certificate Transparency](https://certificate.transparency.dev/)
- [mkcert](https://github.com/FiloSottile/mkcert)

---
🔗 Related: [Part 1 — How My Code Reaches an https:// URL](./20261104_web_deployment_part1_from_code_to_url.md) · [Part 2 — Safer Requests, Automated Deploys](./20261112_web_deployment_part2_cloudflare_tunnel_and_cicd.md) · [Inside the Server: Ports, localhost, and Redis](./20261125_inside_the_server_ports_localhost_redis.md)
