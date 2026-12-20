# Open Worlds shell protocol v1

A multiverse can attach a neighbor at one of twelve pentagonal faces. Its shell identity, local coordinates, residents, governance and history survive a change of neighbors. Each occupied face has one counterpart and one of five twists. A shell has 60 local face/orientation choices and capacity for 12 simultaneous face-sharing neighbors. A chain or cycle is a graph of local alignments. Implementations need no common Euclidean packing or central registry.

## Geometry

The face identifiers are A, N1–N5, F1–F5 and P. They reuse the planetary frame. A standalone machine-readable frame in `frame.json` lists the five corners for every face in counterclockwise order viewed from outside. Index 0 is the first listed corner. Corners belong to three named faces. The file also gives coordinates for drawing the canonical solid, with face planes at unit distance from the origin.

Both parties name a face. R0 aligns corner 0 with corner 0. Rk aligns local corner 0 with peer corner k, for integer k from 0 to 4. Successive positions differ by 72 degrees. The outward normals oppose, so local corner i corresponds to peer corner (k − i) modulo 5. Use the same k at both ends. For R1 the mapping is 1, 0, 4, 3, 2. Edge i→i+1 meets the opposite directed edge on the peer. Local frames remain meaningful when shells detach.

The rotation identifies a connection type geometrically. The parties also choose one shared purpose, such as music or gardens. Each chooses which actions its world allows for that purpose.

## Discovery and identity

Exchange the signed manifest of a prospective neighbor over an agreed channel. Compare its declared topics with your own. Shared topics suggest an introduction and grant no authority. Confirm that you associate the signing key with the operator you intended. A manifest describes a node at the moment of export. The mutually signed agreement fixes the visitor addresses used for that lease.

The identity is a raw Ed25519 public key in 64 lowercase hexadecimal characters, following the existing Open Worlds key convention. It stays the same across reconnections. `node` always names the signer. Every packet is exactly `{"doc":DOCUMENT,"signature":"128 lower-case hex digits"}`. Sign the UTF-8 JSON of DOCUMENT with object keys recursively sorted lexicographically, no whitespace and no ASCII escaping. The allowed fields below use printable ASCII and integers. Reject unknown fields and kinds. Maximum envelope size is 4096 bytes.

| Document | Exact fields in addition to v, kind, node |
|---|---|
| manifest | name, topics, entry |
| bind | pact |
| release | face, rev |

The value of v is `open-worlds.shell/1`. A name is 1–80 printable ASCII characters. Topics are distinct lowercase alphanumeric or hyphenated tags of 1–40 characters starting with an alphanumeric character, at most 24 per manifest. Entry is null for a file-only neighbor, or a visitor-facing HTTPS URL up to 300 characters. Use a lowercase DNS host with dot-separated labels, a 2–63 letter final label, and a slash-terminated path. Each earlier host label has 1–63 alphanumerics or interior hyphens. Path segments use ASCII letters, digits, dot, underscore, tilde or hyphen. Empty interior segments, dot and double-dot segments, query strings, fragments, ports and user information are excluded.

## Agreeing on a seam

A pact has exactly these fields.

| Field | Meaning |
|---|---|
| a, b | Each is [node key, face ID, proposed revision]. A offers, B accepts. Keys must differ. Revisions range from 1 to 2147483647. |
| doors | Two entrance URLs or nulls in A, B order. An accepting operator checks its own entrance before signing. |
| twist | Integer 0 through 4. |
| topic | One shared purpose in the tag format above. |
| issued, until | UTC Unix seconds. Issued is 0 through 9999999999. Lease duration is 1 through 86400 seconds. |
| nonce | A fresh random 16-byte identifier in lowercase hex. |

1. Read the current heads of the two faces. A fresh face starts at revision zero. Agree which two faces to use, a topic, a twist and a lease duration.
2. A signs a bind document with the next revision of each face and a fresh nonce. A commits its own face head atomically and sends the signed proposal to B.
3. B checks A's signature, the whole pact, its own policy, its available face and its next revision. B may decline simply by leaving its face unchanged. If B accepts, it signs an otherwise identical bind document as B, saves its own head and A's evidence, and returns its signed head to A.
4. A verifies and saves B's evidence. A host may open a visiting route only when its current head and the latest known peer head bind the exact same unexpired pact. A may still show an outstanding offer while B's reply is in transit. Retrying the identical packet is harmless.

Local writes must advance the face's current revision by exactly one, except for an identical retry. A live offer reserves that face. Before replacing it, release it, observe its expiry or receive evidence of detachment. Reject an expired new bind or one issued more than 60 seconds in the future. Operators should keep their clocks synchronized.

## Dissolution and reconnection

Either side can sign a release at its next face revision. Commit locally first and close the visiting route immediately. Deliver the release to the other side. A peer head for the expected key and face at a higher revision also supersedes the former agreement. Retain the highest peer revision observed for the current agreement. Reject older or conflicting heads and proposals addressed to a previous local revision. An identical retry may be acknowledged without changing state. Persist local revisions across restarts, even for empty faces. Restoring a stale authority database under the same key risks reusing signed revisions.

If delivery stops, the other side may display the last mutually signed connection until it receives newer evidence or the lease expires. Renewing or attaching elsewhere requires a new agreement. Either party can reuse its released face with a different neighbor. Homes, private records, internal institutions and resident permissions stay with their original multiverse.

A connection gives a willing visitor the peer's signed entrance address. The destination handles admission under its own rules, including WCP where supported. A shell agreement sends no resident keys, diaries, session credentials or world state. World migration remains a separate operation.

## HTTP binding

- GET `/api/federation/manifest` returns this instance's signed manifest.
- GET `/api/federation` returns the manifest, the twelve face summaries and the observation time.
- GET `/api/federation/faces/{id}` returns this endpoint's latest signed head (null for revision zero), revision, and locally observed connection state.
- GET `/api/federation/visit/{id}/{localRevision}` rechecks the current signed agreement at the instant of departure, then redirects to the approved visitor entrance. Closed, stale or file-only routes return 409.
- POST `/api/federation/faces/{id}` accepts one signed face envelope, JSON content type. A remote packet requires a locally signed agreement for that remote key and face. Import the local authorization first. Compare-and-swap prevents two competing writes from taking one face. Success returns the local face summary. An invalid envelope receives 422, a state conflict 409.

A private host may require its own admission before callers reach these routes. The same signed packets also travel by file. An operator may relay them between admitted endpoints without exposing host credentials. Applications following a visiting link should open the visitor-facing URL without forwarding the source session or referrer. Reading a manifest never automatically contacts the advertised address.

## Running two peers

The independent command-line peer uses Python 3.10+ with the cryptography package (40 or later). Store each directory on its operator's private machine. It contains a private signing key in a local SQLite database. Share only the JSON output. The commands below use synthetic peers on one machine and require no hosting or network account.

```sh
python peer.py alder init "Alder Commons" music gardens > alder.json
python peer.py reed init "Reed Observatory" music astronomy > reed.json
python peer.py alder compare reed.json
python peer.py alder offer N2 reed.json F4 1 3 music > offer.json
python peer.py reed accept offer.json > acceptance.json
python peer.py alder receive N2 acceptance.json
python peer.py reed status F4
python peer.py reed release F4 > release.json
python peer.py alder receive N2 release.json
```

The example's 1 is Reed's next F4 revision and its 3 is R3. To publish a browser entrance, pass `--entry https://your-domain.example/welcome/` when initializing. `head FACE` re-exports the local signed record after an interrupted delivery. To reconnect, read both current revisions before issuing the next offer. A locally detached face may be reused directly. Expiry closes a route without changing its revision.

The kit includes a canonical face table, signed interoperability vectors, the JavaScript verifier and the Python peer. Run `node --test conformance.test.mjs` with Node 22.13+ to check the vectors and geometry, independent of a hosted Commons.
