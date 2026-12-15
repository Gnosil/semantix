# Gateway cache identity and stable prefixes

Each gateway instance has one authentication key and one authorization domain.
Do not place users with different permissions behind one instance. For a private
installation, set the following fields in the existing configuration. Use an
immutable, operator-issued revision for both the domain and the deployment.

```toml
# Under [store]
access_revision = "support-east-acl7-kb19"

# Under the corresponding [[upstreams]]
model_revision = "weights12-template4"
stable_prefix = true
```

- Setting `access_revision` namespaces the file store by its SHA-256 suffix,
  disables raw sidecar sessions and retrieval query logs, requires explicit
  model revisions and rejects client scope overrides. Rebuild authorized
  knowledge into the scoped store. Drain old workers on revocation. Changing
  the revision does not physically erase old files, backups or logs. Keep
  configuration, storage and credentials distinct. This is not network isolation.
- The v2 L3 replay fingerprint includes the resolved deployment, model
  revision, configured scope, access revision, prefix policy and conversation.
  The text writer only supports plain chat. Generation options, tools, output
  schemas, extra fields and ambiguous messages skip L3. Streaming reuses the
  same text but changes the framing. Old message-only fingerprints become cold.
- `stable_prefix` is opt-in for Chat Completions. Existing history and system
  instructions stay fixed. Evidence is appended to the last user text as data.
  Nonplain requests bypass this injection. No model-specific tokenizer lives
  here. Verify actual prefix hits and latency at the engine. Do not stack
  multiple rewriting gateways in a single request path.
- See [usage accounting](events.md#gateway-usage-jsonl). A local answer and
  a prefix-cache hit are separate measurements.

Run `go test -race ./gateway ./kernel/cache ./kernel/usage`.
