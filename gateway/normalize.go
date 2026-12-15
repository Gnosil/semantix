package gateway

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"regexp"
	"strings"
)

// chatRequest is the OpenAI-compatible subset the gateway consumes. Unknown
// fields are ignored and forwarded verbatim upstream (the upstream is the
// protocol authority; the gateway only rewrites what it must).
type chatRequest struct {
	Model       string        `json:"model"`
	Messages    []chatMessage `json:"messages"`
	Stream      bool          `json:"stream"`
	Temperature *float64      `json:"temperature"`
}

// chatMessage is one OpenAI chat message. Content may be a plain string or
// a multimodal part array (text/image urls); the gateway only reads text
// parts for query extraction and fingerprints the raw structure. Tool-call
// fields must be preserved verbatim: they are re-marshaled into the
// forwarded request when the L2 injection block rewrites the messages, so
// dropping them would corrupt tool-calling conversations.
type chatMessage struct {
	Role       string `json:"role"`
	Content    any    `json:"content"`
	ToolCalls  any    `json:"tool_calls,omitempty"`
	Name       string `json:"name,omitempty"`
	ToolCallID string `json:"tool_call_id,omitempty"`
	// ReasoningContent is a preserved thinking sequence the client rounds
	// back on assistant turns (GLM preserved-thinking discipline, #293).
	// It must survive the Anthropic conversion verbatim and in position —
	// GLM endpoints degrade quality and cache hits when it is dropped or
	// reordered (spec §3.3). The OpenAI forwarding path keeps it naturally
	// (rewriteOutgoing operates on the decoded raw body).
	ReasoningContent string `json:"reasoning_content,omitempty"`
}

// textParts renders a message content value as its text form: a string is
// used as-is, an array keeps the text parts of each part. Non-text parts
// (image_url etc.) are skipped — they carry no reusable query semantics.
func textParts(content any) string {
	switch v := content.(type) {
	case string:
		return v
	case []any:
		var b strings.Builder
		for _, part := range v {
			m, ok := part.(map[string]any)
			if !ok {
				continue
			}
			if m["type"] != "text" {
				continue
			}
			if s, ok := m["text"].(string); ok {
				b.WriteString(s)
			}
		}
		return b.String()
	default:
		return ""
	}
}

var whitespace = regexp.MustCompile(`\s+`)

// normalizeQuery trims and collapses whitespace so semantically identical
// user turns map to the same cache key (same discipline as kernel sanitize).
func normalizeQuery(s string) string {
	return strings.TrimSpace(whitespace.ReplaceAllString(s, " "))
}

// lastUserText returns the normalized text of the last user message, which
// is the L2/L3 retrieval query (design §3.3 step 2).
func lastUserText(messages []chatMessage) (string, bool) {
	for i := len(messages) - 1; i >= 0; i-- {
		if messages[i].Role != "user" {
			continue
		}
		if q := normalizeQuery(textParts(messages[i].Content)); q != "" {
			return q, true
		}
	}
	return "", false
}

// contextHash fingerprints the full messages array (role + content) so the
// same query under a different conversation history never reuses another
// session's cached outcome (design §3.5: messages-context fingerprint).
func contextHash(messages []chatMessage) (string, error) {
	raw, err := json.Marshal(messages)
	if err != nil {
		return "", fmt.Errorf("gateway: fingerprint messages: %w", err)
	}
	sum := sha256.Sum256(raw)
	return hex.EncodeToString(sum[:]), nil
}

// parseChatRequest decodes the request body and runs the required structural
// checks (model present, non-empty messages, last user text available).
func parseChatRequest(body []byte) (*chatRequest, error) {
	var req chatRequest
	if err := json.Unmarshal(body, &req); err != nil {
		return nil, fmt.Errorf("invalid request body: %w", err)
	}
	if strings.TrimSpace(req.Model) == "" {
		return nil, fmt.Errorf("model is required")
	}
	if len(req.Messages) == 0 {
		return nil, fmt.Errorf("messages must not be empty")
	}
	if _, ok := lastUserText(req.Messages); !ok {
		return nil, fmt.Errorf("no user message with text content found")
	}
	return &req, nil
}

// answerHash versions the replay contract independently of the retrieval query.
// Streaming changes framing only. Never promote old message-only fingerprints.
func (g *Gateway) answerHash(messages []chatMessage, alias string, up UpstreamConfig) (string, error) {
	h, err := contextHash(messages)
	if err != nil {
		return "", err
	}
	raw, err := json.Marshal([]string{"plain-chat-v2", g.cfg.Store.AccessRevision, g.cfg.Store.Scope,
		alias, up.Name, up.BaseURL, up.Vendor, up.UpstreamModel, up.ModelRevision, fmt.Sprint(up.StablePrefix), h})
	if err != nil {
		return "", err
	}
	sum := sha256.Sum256(raw)
	return hex.EncodeToString(sum[:]), nil
}

// plainContract validates original fields before parser defaults or adapters
// discard them. The replay writer only implements one text completion.
func plainContract(raw []byte, req *chatRequest) bool {
	b, ok := plainObject(raw)
	if !ok || b["model"] == nil || b["messages"] == nil {
		return false
	}
	for k, v := range b {
		switch k {
		case "model", "messages":
		case "stream":
			if string(v) != "true" && string(v) != "false" {
				return false
			}
		default:
			return false
		}
	}
	var msgs []json.RawMessage
	if json.Unmarshal(b["messages"], &msgs) != nil || len(msgs) != len(req.Messages) {
		return false
	}
	for i, rawMsg := range msgs {
		obj, ok := plainObject(rawMsg)
		if !ok || len(obj) != 2 || obj["role"] == nil || obj["content"] == nil {
			return false
		}
		if _, ok := req.Messages[i].Content.(string); !ok {
			return false
		}
		switch req.Messages[i].Role {
		case "user", "system", "assistant", "developer":
		default:
			return false
		}
	}
	return true
}

// json.Unmarshal alone would silently accept duplicate object keys.
func plainObject(raw []byte) (map[string]json.RawMessage, bool) {
	dec := json.NewDecoder(bytes.NewReader(raw))
	if t, e := dec.Token(); e != nil || t != json.Delim('{') {
		return nil, false
	}
	fields := map[string]json.RawMessage{}
	for dec.More() {
		k, e := dec.Token()
		name, ok := k.(string)
		if e != nil || !ok || fields[name] != nil {
			return nil, false
		}
		var value json.RawMessage
		if dec.Decode(&value) != nil {
			return nil, false
		}
		fields[name] = value
	}
	// The enclosing request has already passed json.Unmarshal.
	return fields, true
}
