# ADR-083 — A web service is a tool served by FastMCP from its OpenAPI description, and its secret stays in the bridge

**Date**: 2026-12-11
**Status**: accepted, builds on [ADR-036](ADR-036-command-sheets-are-drawn-up-from-machine-readable-sources-only.md) for the sheets, [ADR-054](ADR-054-the-bridge-runs-an-order-that-names-a-tool-from-its-accepted-sheet-recognised-with-hassil.md) for the orders and [ADR-075](ADR-075-the-tools-are-described-served-launched-and-watched-through-one-port-per-role.md) for the ports

## Context

#311 asks that a web service described by OpenAPI be a tool like any other. The maintainer decided on 2026-12-06 that the description is turned into an MCP server by FastMCP, over stdio, rather than run by an action of its own, and accepted FastMCP's licence, Apache-2.0. On 2026-12-11 he added that each service is declared apart, that the agent is offered only the operations accepted, however many the service has, and that a secret is never in the settings, the log, a sheet, the arguments of a process nor the agent's reach.

A web service differs from the other tools in three ways. Its description is usually a link, which another may change after it was accepted. It may hold hundreds of operations, where a tool is accepted whole. It often wants a secret, while the agent starts the servers of its tools as its own children, with its own environment.

## Decision

- **A source of the tool description port**, `aican-tool-description-openapi`, reads the key `openapi` of a `[[tools]]` table: the description, the address, the operations and, when the service wants one, the secret. Its commands are actions of the kind `mcp-tool`, so the family of actions stays closed and `aican-tool-call-mcp` runs them. The server of the action is `aican-serve-openapi`, an internal executable of the package, which FastMCP generates from the description each time it starts.
- **The declaration says where and what, the description only how.** The address, and each operation as a method and a path, are written in the settings, so they are part of what is accepted in the terminal, and asked about again when they change. The description must give that address and those operations; every other operation is cut out of it before FastMCP reads it. The name of a command comes from its method and its path, not from the name the description gives it. A description that changes after it was accepted can therefore change neither the address, the methods nor the paths, nor make one operation pass for another; a change of parameters is asked about, as for any tool, and the MCP adapter refuses to call an operation whose parameters are not those accepted.
- **Nothing goes elsewhere.** No redirection of the service is followed, and neither the proxies nor the credentials of the environment are used. An operation that the description places at an address of its own is refused.
- **A secret is named, never written.** The settings name the variable of the bridge's environment that holds it and the security scheme of the description it goes to: an API key in a header or an HTTP bearer token. A scheme that would put it in the address, where it could be logged, is refused. The variable's name is all that the sheet and the process's arguments hold; the MCP adapter passes its value to the server it starts and to no other, and hides that value wherever the server's answer or failure says it. FastMCP's log is off.
- **A tool that needs a secret is served to the agent through the running bridge.** A source says which variables its tool needs. For such a tool, the agent is given a relay to start, `aican-serve-tool --through <socket>`, which joins its standard input and output to a Unix socket of the bridge, in the user's runtime directory and open to the user alone; the bridge starts the real `aican-serve-tool` for each connection, in its own environment. The agent's environment, which takes only the variables its settings name, never takes one that holds a secret, even named.
- **A reading goes through the agent.** An operation with `GET`, `HEAD` or `OPTIONS` is marked as read-only, so it is never a direct order.
- **The licences.** FastMCP, `fastmcp-slim` with its `client` and `server` extras, is under Apache-2.0, already on the allow-list, and its text goes in the third-party notices. It requires email-validator, under the Unlicense, accepted by the maintainer for that package alone, pinned to the version examined in the `ignore-packages` of this package.

## Consequences

- An order to a web service starts Python and FastMCP, about one second on the maintainer's machine, then reads the description again.
- A program that runs as the user can read the bridge's environment in `/proc`, as it can read its memory: the secret is kept out of what the agent is given, not out of the reach of a program the user lets it run.
- Only descriptions in JSON, OpenAPI 3, are read, up to 8 MB. An operation of more than 56 characters once named is refused, since FastMCP would cut its name.
- The secret must be in the environment of the bridge's service; when it is not, the order fails and says which variable is missing.
- FastMCP brings about twenty packages, the most of any adapter.

## Alternatives considered

- **An HTTP action of the core**: set aside by the maintainer on 2026-12-06; a server generated by a maintained tool does the same with nothing to write.
- **Every operation of the description offered**: the agent would be handed hundreds of tools, and a new operation of the service would be callable before it was accepted.
- **The secret in a file that the settings name**: the agent's own tools can read a file of the user.
- **The secret in the agent's environment**: the agent and every server it starts would hold it.
- **The service served in the bridge's own MCP server**: it would need no socket, but every tool served that way would go through the adapter of the assistant, where the tool server port already presents them.
- **HTTP basic and OAuth 2**: left out until a service asks for one; OAuth needs a token to renew.
