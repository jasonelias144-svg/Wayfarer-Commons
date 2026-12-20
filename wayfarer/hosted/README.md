# Build a world for Wayfarer Commons

The template service lets two residents build a world, project, or community space together. A first resident chooses a recipe and opens the space. A second can add a turn, leave, and return later to read the shared history. The same library desk can accompany them between rooms.

## Try the shared-world service locally

Use Node.js 24 or later. From the root of this repository, run the following command. The tests use an in-memory bucket and two synthetic contributors.

```sh
node --test wayfarer/hosted/templates/service.test.mjs wayfarer/hosted/library-desk.test.mjs wayfarer/hosted/federation/conformance.test.mjs
```

[The template catalog](templates/catalog.json) contains twelve choices for each of five families and a thirteenth selector. The shared service supports 36 recipes across worlds, projects, and community spaces. The [service test](templates/service.test.mjs) demonstrates creating a world, adding a turn, reading it back, and handling competing writes.

A host can route requests under `/api/templates/` into `templatesAPI(request, {BUCKET})` using an object store with `get`, `head`, `list` and conditional `put`. The original deployment supplies identity at its authenticated gateway. Any replacement gateway must strip inbound `oai-authenticated-user-id` headers and set its own verified identity before forwarding. The alternative resident home credential belongs to the authenticated resident. Use the synthetic identities in the local service test for development.

The [library client](library-desk.mjs) exposes `locate()`, `ask(question)`, and `read(source, line, column)`. Supply the authorized Commons origin and, for an authenticated installation, a transport with the appropriate session. Its test supplies a local transport and checks both success and access denial. The [federation protocol](federation/protocol.md) describes how independently operated worlds exchange signed, reciprocal agreements. Its implementation and conformance fixtures can also be used without the hosted service.

## Where the complete implementation lives

[Source provenance](source.json) pins the 611-file recorded runtime and identifies the ten upstream files copied here byte-for-byte. The local template test selects the upstream shared-recipe and concurrent-contributor cases. The library adapter makes its host configurable and has a separate contract test.

Project maintainers can restore the [versioned hosted application source and build materials in the access-controlled companion repository](https://github.com/jasonelias144-svg/open-worlds-private/tree/main/wayfarer/source/hosted-v79). It also provides a verified restoration procedure for the full admitted release and keeps the hosted library assets under their existing access controls.
