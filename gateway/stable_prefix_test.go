package gateway

import (
	"encoding/json"
	"reflect"
	"semantix/kernel/inject"
	"strings"
	"testing"
)

func TestStablePrefixKeepsSystemAndHistory(t *testing.T) {
	g := newTestGateway(t, "http://127.0.0.1:1")
	up := g.cfg.Upstreams[0]
	up.StablePrefix = true
	raw := []byte(`{"model":"deepseek-chat","messages":[{"role":"system","content":"fixed instructions"},{"role":"user","content":"previous"},{"role":"assistant","content":"history"},{"role":"user","content":"question"}]}`)
	req, err := parseChatRequest(raw)
	if err != nil {
		t.Fatal(err)
	}
	for _, data := range []string{"evidence v1", "evidence v2"} {
		wire := g.rewriteOutgoing(raw, req, up, &inject.Injection{Text: data})
		var result chatRequest
		if err := json.Unmarshal(wire, &result); err != nil {
			t.Fatal(err)
		}
		if len(result.Messages) != 4 || !reflect.DeepEqual(result.Messages[:3], req.Messages[:3]) {
			t.Fatalf("changed prefix %s", wire)
		}
		tail := result.Messages[3]
		if tail.Role != "user" || !strings.HasPrefix(textParts(tail.Content), "question") || !strings.HasSuffix(textParts(tail.Content), data) {
			t.Fatalf("wrong final turn: %s", wire)
		}
	}
}
