package ingest

import (
	"io"
	"os"
	"path/filepath"
	"slices"
	"testing"

	"semantix/kernel/bm25"
	"semantix/kernel/slice"
)

func TestPipelineReplayRetainsFeedbackOnce(t *testing.T) {
	for _, wrapped := range []bool{false, true} {
		name := "file"
		if wrapped {
			name = "store-interface"
		}
		t.Run(name, func(t *testing.T) {
			dir := t.TempDir()
			db := filepath.Join(dir, "db")
			st, err := slice.NewFileStore(db)
			if err != nil {
				t.Fatal(err)
			}
			defer st.(io.Closer).Close()
			p := Pipeline{Store: st, Index: bm25.New(), Extractor: slice.NewExtractor(), Scope: slice.Project, Project: "demo"}
			if wrapped {
				p.Store = struct{ slice.Store }{st}
			}
			run := func(session string) {
				t.Helper()
				path := filepath.Join(dir, session+".jsonl")
				if err := os.WriteFile(path, []byte("{\"role\":\"user\",\"content\":\"router regression\"}\n"), 0600); err != nil {
					t.Fatal(err)
				}
				src, err := NewJSONLSource(path)
				if err != nil {
					t.Fatal(err)
				}
				if _, err := p.Run(src); err != nil {
					t.Fatal(err)
				}
			}
			run("first")
			rows, err := st.List(slice.Project)
			if err != nil || len(rows) != 1 {
				t.Fatalf("rows=%v err=%v", rows, err)
			}
			item := rows[0]
			item.Weight = 0.75
			if err := st.Put(item); err != nil {
				t.Fatal(err)
			}
			stats := slice.SliceStats{Hits: 3, Injected: 2, Useful: 1, LastUsed: 100}
			if err := st.UpdateStats(item.ID, stats); err != nil {
				t.Fatal(err)
			}
			run("first")
			run("second")
			run("second")
			check := func(got *slice.Slice) {
				t.Helper()
				if got == nil || got.Stats != stats || got.Weight != item.Weight || !slices.Equal(got.Meta.SourceSessions, []string{"first", "second"}) {
					t.Fatalf("replay changed feedback or sources: %+v", got)
				}
			}
			hits, err := p.Index.Search("router", 1, slice.Project)
			if err != nil || len(hits) != 1 {
				t.Fatalf("hits=%v err=%v", hits, err)
			}
			check(hits[0].Slice)
			if err := st.(io.Closer).Close(); err != nil {
				t.Fatal(err)
			}
			reopened, err := slice.NewFileStore(db)
			if err != nil {
				t.Fatal(err)
			}
			defer reopened.(io.Closer).Close()
			got, err := reopened.Get(item.ID)
			if err != nil {
				t.Fatal(err)
			}
			check(got)
		})
	}
}
