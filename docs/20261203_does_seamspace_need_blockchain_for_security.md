# [Weekly 5-min Tech Talk] Does Seamspace Need Blockchain for Security?

<table>
  <tr>
    <th>Presenter</th>
    <td>Olivia Lee</td>
  </tr>
  <tr>
    <th>Date</th>
    <td>2026-12-03</td>
  </tr>
  <tr>
    <th>Keywords</th>
    <td><code>Blockchain</code>, <code>Hash Chain</code>, <code>Tamper Evidence</code>, <code>Audit Log</code>, <code>Right to Erasure</code>, <code>COPPA</code>, <code>FERPA</code>, <code>Certificate Transparency</code>, <code>Open Badges 3.0</code></td>
  </tr>
</table>


---

## 1. TL;DR

* Putting student records on a blockchain would **not** make Seamspace more secure. Blockchain adds no confidentiality, and anything written on-chain cannot be deleted, which clashes with retention and deletion rules for children's and students' data (COPPA, school contracts under FERPA and state law, GDPR).
* Blockchain's one idea we can use is **tamper evidence**: each record carries the hash of the one before it. We can get that from our existing database with a **hash-chained audit log** plus an outside "witness", with no blockchain involved.
* The one place worth a closer look is **certificates and credentials**, which outsiders must be able to verify. Even there, the education standard (Open Badges 3.0) relies on digital signatures, not a blockchain.

---

## 2. Problem & Background

Blockchain is often suggested as a way to strengthen the security of services that hold sensitive data. This talk tests that idea on Seamspace, an edtech journaling service. Before spending time on it, we need to ask two questions. What does blockchain actually guarantee? And are those guarantees the ones we need?

### 2.1 What blockchain actually guarantees

Blockchain combines two ideas. Picture the **guestbook** at the front desk of our "server building" from the deployment talks.

1. **Hash chain: every page records the fingerprint (hash) of the page before it.**
   Secretly edit page 3, and page 3's fingerprint changes. It no longer matches the "previous fingerprint" written on page 4, so the edit is detected. This **does not prevent** edits; it only makes them **visible**. It is the same SHA-256 "cryptographic face of hash" from Sujee's [Python `dict` talk](./20261125_dissecting_python_dict_the_two_faces_of_hash.md).
2. **Distributed consensus: many buildings each keep a copy of the guestbook.**
   Even if someone rewrites every page from page 3 onward, their copy no longer matches everyone else's. A new page is only added when the network accepts it under its consensus rules.

```mermaid
flowchart LR
    P1["Page 1<br/>prev: 0000<br/>Teacher A opened alert<br/>hash: 7f2a"] --> P2["Page 2<br/>prev: 7f2a<br/>Consent checked<br/>hash: c91e"]
    P2 --> P3["Page 3 (secretly edited)<br/>prev: c91e<br/>View record changed<br/>hash: 5d3a → e04b"]
    P3 --> P4["Page 4<br/>prev: 5d3a ≠ e04b ❌<br/>Alert sent<br/>hash: 88b0"]
    style P3 stroke:#e5534b,stroke-width:3px
    style P4 stroke:#d4a72c,stroke-width:2px
```

*(Hash values are illustrative.)*

The hash chain can be added to any ordinary database. **The part that only blockchain provides is the second idea: several parties that do not trust each other sharing one record with no central administrator.**

| What blockchain gives you | What blockchain does **not** give you |
| :--- | :--- |
| Detection of edits to past records | **Confidentiality.** Every participant holds a full copy. |
| No single party can quietly rewrite history | Truth of what was written. A lie, once recorded, is kept forever. |
| A shared ledger among parties with no common admin | Protection against server breaches, account takeover, or key theft |

### 2.2 What Seamspace has to protect

Our most valuable data is **students' emotional records**: private stories (journals), their SEL-based AI analysis, distress signals from private posts that alert teachers, and consent and view logs. The edu product is used in K-12 schools, so rules for children's and students' data apply. That includes US rules for any service offered to US schools.

The six threats to this data:

1. **External breach:** a server or database is compromised and records leak in bulk
2. **Account takeover:** a student or teacher password or token is stolen
3. **Insider misuse:** someone with access views records they do not need
4. **Record tampering:** alert, view, or consent logs are edited after the fact to dodge responsibility
5. **Service outage:** failure or attack makes the service unusable during class
6. **Failure to delete:** a school or parent asks us to delete data and we cannot (a regulatory risk, not a technical one)

### 2.3 Matching threats to blockchain

| Threat | Does blockchain help? | Why | What actually helps |
| :--- | :---: | :--- | :--- |
| 1. External breach | ❌ (worse if content goes on-chain) | It adds no confidentiality, and anything on-chain is copied to every node | Encryption at rest, data minimization, network controls (Cloudflare, firewall) |
| 2. Account takeover | ❌ | Requests from a stolen account are logged as "valid" | Teacher MFA, token expiry, unusual login detection |
| 3. Insider misuse | △ after the fact | Cannot stop the viewing; only records that it happened | Role-based access, view consent checkbox, server-side access logs |
| 4. Record tampering | ✅ | The hash chain exposes edits | Hash-chained audit log (Section 3), **no blockchain needed** |
| 5. Service outage | ❌ | Only the ledger is replicated. The app, the main DB, and the content still run on our servers | Backups, monitoring, automated redeploys |
| 6. Failure to delete | ❌ direct conflict | It is built to be undeletable | Retention periods, a deletion API, a school request process |

In one line: Seamspace's real problem is **"who can *see* the records"**, not "who can *change* them". Blockchain answers the second question.

### 2.4 Why adopting it would actually hurt

1. **It conflicts with deletion duties.** This is the biggest reason.
   * **US COPPA:** The amended rule took effect on 2025-06-23, with full compliance required from 2026-04-22. It **prohibits keeping data from children under 13 indefinitely** and requires a written policy with retention periods and deletion triggers.
   * **US FERPA:** For a school to share student data with a vendor, the school must be able to **direct how the vendor keeps and deletes it**. FERPA itself sets no deletion deadline. Deletion comes from the school's instructions, the contract, and state laws, many of which require deletion on request or at contract end.
   * **EU GDPR:** The clash between the right to erasure (Article 17) and blockchain immutability is a long-running debate. EDPB Guidelines 02/2025 (final version adopted 2026-07-07) say storing personal data on-chain is generally **not advisable**, and that technical impossibility does not excuse non-compliance.
   * **Korea PIPA:** A 2022 amendment to the Enforcement Decree lets irreversible anonymization count as deletion when permanent deletion is technically very hard. That is a Korean rule and does not carry over to US school contracts, and free-text emotional journals are hard to anonymize.

   In US school procurement, "storage that can never be deleted" is not a selling point. **It is something we would have to explain away in contract review.**

2. **"Only the hash on-chain" still leaves problems.** The standard workaround is to keep the content in our DB and put only its hash on-chain. But the EDPB treats a hash of personal data as personal data too. A plain (unsalted) hash of a short entry like "feeling down today" can be guessed by hashing likely candidates. A keyed or salted hash, with the key deleted on request, reduces this, but it adds key management. And all we gain is tamper evidence, which Section 3 delivers without a chain.

3. **Decentralization means nothing for us.** In practice, one party writes Seamspace records: our server. If we run every node of a private chain ourselves, we can still rewrite it whenever we want. **It becomes a slow, expensive database.** Public chains add fees and latency, and connecting student data to a public network is far harder to justify.

4. **Key management comes back to the center.** On a blockchain, a lost key cannot be recovered. We cannot hand keys to elementary school students, so our server would hold them. At that point, users must trust our server again, which is exactly where we are today.

5. **A side note, not proof.** AWS ended its ledger database, **QLDB, on 2025-07-31**. QLDB was a centralized ledger, not a blockchain, and AWS did not give low demand as the reason. What it does show: AWS's own suggested replacement for audit use cases is an ordinary relational database (Aurora PostgreSQL) with audit logging.

---

## 3. Solution & Architecture

**Keep the data where it is. Add a hash-chained audit log only where tamper evidence matters.** We borrow the useful part of blockchain and leave the rest.

### 3.1 Log actions, not content

Journal text never goes into the log. We only record **who did what, and when**:

* A teacher opened a distress-signal alert in the mailbox (including the consent checkbox)
* An admin accessed a student's records
* A consent status changed
* A school's deletion request was processed

### 3.2 Three steps

```mermaid
flowchart LR
    A["App server"] -->|"1. INSERT only<br/>(no UPDATE/DELETE)"| L[("audit_log<br/>prev_hash + hash")]
    L -->|"2. Nightly batch<br/>re-computes the chain"| V{"Chain valid?"}
    V -->|yes| W["3. Latest hash →<br/>outside witness<br/>(locked bucket / Git repo)"]
    V -->|no| X["Alert: tampering detected"]
```

1. **Each row stores the previous row's hash.** `hash = SHA256(prev_hash + body)`. Editing one row breaks every row after it.
2. **Remove the ability to edit.** The app's DB account gets INSERT on the audit table, but not UPDATE or DELETE.
3. **Hand the latest hash to an outside witness.** Once a day, store the newest hash somewhere we do not control alone, such as a write-locked bucket on another cloud or a separate Git repo. Even if someone rewrites our entire log, it will not match the witness.

Step 3 is the cheapest imitation of blockchain's "everyone keeps a copy". One or two witnesses replace hundreds of nodes.

```python
# Append one audit row (Django, concept only)
import hashlib, json

def append_audit(actor_id, action, target_id):
    prev = AuditLog.objects.order_by("-id").first()
    prev_hash = prev.hash if prev else "0" * 64
    body = json.dumps({"actor": actor_id, "action": action,
                       "target": target_id}, sort_keys=True)
    h = hashlib.sha256((prev_hash + body).encode()).hexdigest()
    return AuditLog.objects.create(body=body, prev_hash=prev_hash, hash=h)
```

In production, add a lock so two rows cannot be appended at the same moment. Verification is one batch job that recomputes the hashes from the first row and compares them.

**The log has the same deletion tension in miniature.** IDs are personal data too (COPPA counts persistent identifiers). So use an internal pseudonymous ID, delete the ID-to-student mapping when a deletion request comes in, and close the log in periods (for example, yearly). An old period can then be dropped under the retention policy while its final hash is kept.

### 3.3 Alternatives considered

| Option | Tamper evidence | Can delete student data | Cost | Verdict |
| :--- | :---: | :---: | :---: | :--- |
| Public blockchain | ✅ | ❌ | Fees + latency | Rejected |
| Private blockchain (we run all nodes) | △ we can still rewrite | ❌ | High | Rejected |
| Hash-chained audit table + outside witness | ✅ | ✅ content stays deletable; the log needs its own retention plan | One table + one batch job | **Chosen** |
| Ready-made ledger tools (Azure SQL Ledger, immudb, ScalarDL) | ✅ | ✅ | Depends | Revisit if we outgrow the table |

*(pgAudit gives detailed audit logging for PostgreSQL, but no cryptographic tamper evidence by itself.)*

### 3.4 This is how Certificate Transparency works

This links to the certificates and HTTPS session. **Certificate Transparency (CT)** records publicly trusted TLS certificates in append-only logs (major browsers require it). It uses a Merkle tree, a tree of hashes, so anyone can detect tampering. Browsers check that a certificate was logged, independent monitors audit the logs, and **no blockchain is involved**. Internet-scale security infrastructure already solves tamper evidence this way.

### 3.5 The one place worth exploring: certificates and credentials

Suppose an education service issues certificates, for example for completing a course. That is the rare kind of data that **outside parties must verify**. There is the issuer (us), the holder, and the verifier (a school or employer), and the verifier wants to check authenticity on its own, not just take our website's word for it.

* **Open Badges 3.0**, the education standard for digital credentials, follows the W3C Verifiable Credentials model and is verified by the **issuer's digital signature**.
* Some vendors add a blockchain layer on top, but the standard does not require one.
* With a single issuer, there is no need for multi-party consensus. A signature is enough.
* The verifier still needs our public key, and a revocation list if we ever revoke credentials, so we must host those reliably.

Suggestion: when designing any credential system, put **Open Badges 3.0 signed credentials** on the checklist. If "blockchain credentials" is wanted as a marketing phrase, treat that as a branding decision, not a security one.

---

## 4. Practical Takeaways

| Area | Recommendation | Reason |
| :--- | :--- | :--- |
| Student records | Do not use blockchain | Conflicts with retention and deletion requirements (COPPA, school contracts); adds no confidentiality |
| View / consent / alert logs | Hash-chained audit log + outside witness | Tamper evidence for the cost of one table |
| Certificates / credentials | Consider Open Badges 3.0 signed credentials | Third-party verification is needed here; signatures suffice |

* **For a service like this, preventing leaks comes first.** Standard controls such as encryption at rest, multi-factor authentication, and a clear retention policy do more for security than a blockchain would.
* **Before saying "use blockchain", name the parties who distrust each other.** If you cannot, you need a database with good access controls.
* **Pitfalls:** never write content or raw personal data into the audit log, only IDs and actions. Decide the log's own retention period too. "Append-only" does not mean "keep forever".

---

## 5. Glossary & FAQ

### Glossary

* **Hash chain:** A sequence of records where each one includes the hash of the previous one, so editing any record breaks the chain after it.
* **Tamper evidence:** A property that does not stop edits but guarantees they are detected. This is different from tamper *proof*.
* **Distributed consensus:** A process where many independent nodes agree on the next record, so no single party can rewrite history.
* **Off-chain:** Data stored outside the blockchain, usually with only a hash or pointer stored on-chain.
* **Merkle tree:** A tree of hashes in which each parent is the hash of its children. It allows efficient proof that a record is included in a log and that the log only grew.
* **Certificate Transparency (CT):** Public, append-only logs of issued TLS certificates, built on Merkle trees, that anyone can audit.
* **Right to erasure:** The legal right to have one's personal data deleted (GDPR Art. 17). In the US, COPPA limits how long children's data may be kept, and schools direct deletion of student data through contracts under FERPA and state laws.
* **Open Badges 3.0 / Verifiable Credentials:** Standards for digital credentials that anyone can verify through the issuer's cryptographic signature.

### FAQ

* **Q. Isn't blockchain "unhackable"? Wouldn't it protect our data?**
  A. It protects the *history* from silent rewrites, not the *content* from being read. A breach of our servers or a stolen account is unaffected, and more copies mean more exposure.
* **Q. What if we encrypt the data and put it on-chain?**
  A. Encrypted data is still personal data, and it can never be removed. If the key leaks or encryption weakens years later, it is exposed forever. Deleting the key ("crypto-shredding") is a possible workaround, and the EDPB lists it as one approach in the EU. In a US school contract, we would still have to explain why undeletable ciphertext counts as deleted.
* **Q. Why not a private chain like Hyperledger?**
  A. If we run every node, we can still rewrite it. We pay blockchain's cost without its main benefit.
* **Q. Couldn't a malicious admin rewrite the whole audit table, hashes included?**
  A. Yes, and that is why step 3 exists. The daily hash held by an outside witness would no longer match.
* **Q. Is there any case where we *should* use blockchain?**
  A. When several organizations that do not trust each other must write to one shared record with no central operator. Seamspace does not have that today.

---

## 6. References

* [FERPA vs COPPA Compliance: A Practical Guide to Student Data Privacy in 2026 (PrivacyLawMap)](https://privacylawmap.com/blog/ferpa-vs-coppa-compliance-student-data-privacy-guide)
* [FERPA's school official exception and deletion control (CDT)](https://cdt.org/?p=12827)
* [EDPB Guidelines 02/2025 on processing of personal data through blockchain technologies, v2.0](https://www.edpb.europa.eu/system/files/2026-07/edpb_guidelines_202502_blockchain_v2_en.pdf)
* [FTC finalizes changes to COPPA (DLA Piper)](https://www.dlapiper.com/en/insights/publications/2025/01/ftc-finalizes-changes-to-coppa)
* [Korea PIPA Enforcement Decree amendment on deletion for blockchain (Newsis, KR)](https://www.newsis.com/view/NISX20220711_0001939142)
* [AWS discontinues Amazon QLDB (InfoQ)](https://www.infoq.com/news/2024/07/aws-kill-qldb)
* [Replace Amazon QLDB with Amazon Aurora PostgreSQL for audit use cases (AWS)](https://aws.amazon.com/blogs/database/replace-amazon-qldb-with-amazon-aurora-postgresql-for-audit-use-cases/)
* [RFC 9162: Certificate Transparency Version 2.0](https://rfc-editor.org/rfc/rfc9162)
* [Transparent Logs for Skeptical Clients (Russ Cox)](https://research.swtch.com/tlog)
* [Open Badges 3.0 (Dublin Core MSI)](https://msi.dublincore.org/standards/open-badges)
