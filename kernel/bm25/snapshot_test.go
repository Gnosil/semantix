package bm25

import (
	"testing"

	"semantix/kernel/slice"
)

func TestIndexOwnsMetadataAndReturnsIndependentHits(t *testing.T) {
	ix := New()
	item := &slice.Slice{ID: "x", Scope: slice.Project, Content: []byte("router cache")}
	item.Meta.Deps = map[string]string{"src.go": "a"}
	item.Meta.Mtimes = map[string]int64{"src.go": 1}
	item.Meta.SourceSessions = []string{"first"}
	mustInsert(t, ix, item)

	mutate := func(s *slice.Slice) {
		s.Meta.Deps["src.go"] = "b"
		s.Meta.Mtimes["src.go"] = 2
		s.Meta.SourceSessions[0] = "changed"
	}
	search := func() *slice.Slice {
		t.Helper()
		hits, err := ix.Search("router", 1, slice.Project)
		if err != nil || len(hits) != 1 {
			t.Fatalf("hits=%v err=%v", hits, err)
		}
		m := hits[0].Slice.Meta
		if m.Deps["src.go"] != "a" || m.Mtimes["src.go"] != 1 || len(m.SourceSessions) != 1 || m.SourceSessions[0] != "first" {
			t.Fatalf("metadata changed outside index: %+v", m)
		}
		return hits[0].Slice
	}

	mutate(item)
	mutate(search())
	search()
}
