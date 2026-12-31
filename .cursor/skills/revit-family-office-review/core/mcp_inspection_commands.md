# MCP inspection command map

Use the connected app tools when available.

| Review need | Read operation |
|---|---|
| Connected document | application list |
| Document identity and units | get document info |
| Categories and counts | list categories |
| Nested families | list families |
| Elements and extents | query elements |
| Parameters and type parameters | get element with type parameters |
| Family types | list types |
| Materials | list materials |
| Views | list views and capture view |
| Warnings | list warnings |
| Connectors | query connector elements and inspect connector data |

Tool names vary by MCP implementation. The skill must use the endpoint's advertised schema and mark unavailable operations as Not exposed. It must never fabricate a result from a missing operation.
