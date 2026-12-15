package gateway

import (
	"net/http/httptest"
	"semantix/kernel/slice"
	"strings"
	"testing"
)

func TestPlainResultNeverReplaysForChangedContract(t *testing.T) {
	up := &testUpstream{plain: `{"choices":[{"message":{"role":"assistant","content":"{}"}}]}`}
	backend := httptest.NewServer(up.handler())
	defer backend.Close()
	g := newTestGateway(t, backend.URL)
	srv := httptest.NewServer(g)
	defer srv.Close()
	h, err := g.answerHash([]chatMessage{msg("user", "hello world")}, "deepseek-chat", g.cfg.Upstreams[0])
	if err != nil {
		t.Fatal(err)
	}
	seed(t, g, &slice.Slice{ID: "plain", Type: slice.Result, Scope: slice.Project, Content: []byte("hello world hello world plain reply"), Meta: slice.SliceMeta{L3Safe: true, ContextHash: h, Model: "deepseek-chat", Origin: slice.OriginSessionAuto}})
	base := chatBody("deepseek-chat", "hello world", false)
	for _, extra := range []string{`"response_format":{"type":"json_object"}`, `"tools":[]`, `"temperature":0`, `"stream":false`, `"unknown":true`} {
		before := up.callCount()
		_, out := postChat(t, srv, "test-key", strings.TrimSuffix(base, "}")+","+extra+"}")
		if up.callCount() != before+1 || respContent(t, out) != "{}" {
			t.Fatalf("contract %s received cache: %s", extra, out)
		}
	}
	g.cfg.Upstreams[0].ModelRevision = "next"
	resp, out := postChat(t, srv, "test-key", base)
	if respContent(t, out) != "{}" || resp.Header.Get("x-semantix-cache") == "hit" {
		t.Fatal("served old revision")
	}
}

func TestAuthorizationRevisionIsolatesStore(t *testing.T) {
	g := newTestGateway(t, "http://127.0.0.1:1")
	cfg := *g.cfg
	cfg.Upstreams = append([]UpstreamConfig(nil), cfg.Upstreams...)
	cfg.Store.AccessRevision = "team-1-v1"
	if bad, err := New(&cfg); err == nil {
		bad.Close()
		t.Fatal("unversioned deployment accepted")
	}
	cfg.Upstreams[0].ModelRevision = "w1"
	a, err := New(&cfg)
	if err != nil {
		t.Fatal(err)
	}
	defer a.Close()
	seed(t, a, &slice.Slice{ID: "restricted", Type: slice.Result, Scope: slice.Project, Content: []byte("restricted")})
	cfg.Store.AccessRevision = "team-1-v2"
	b, err := New(&cfg)
	if err != nil {
		t.Fatal(err)
	}
	defer b.Close()
	if items, err := b.store.List(slice.Project); err != nil || len(items) != 0 {
		t.Fatal("old ACL data still visible", err)
	}
	r := httptest.NewRequest("POST", "/v1/chat/completions", nil)
	r.Header.Set("X-Semantix-Scope", "user")
	if _, err := a.resolveScope(r); err == nil {
		t.Fatal("client-controlled scope")
	}
	if a.cfg.Ingest.SessionsDir != "" {
		t.Fatal("raw session persistence still on")
	}
}
