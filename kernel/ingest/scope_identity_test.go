package ingest

import (
	"io"
	"os"
	"path/filepath"
	"testing"

	"semantix/kernel/bm25"
	"semantix/kernel/slice"
)

func TestPipelineKeepsIdenticalPromptsInSeparateScopes(t *testing.T) {
	for _, order := range [][]slice.Scope{{slice.Project, slice.User}, {slice.User, slice.Project}} {
		t.Run(order[0].String()+"-first", func(t *testing.T) {
			dir := t.TempDir()
			input := filepath.Join(dir, "session.jsonl")
			if err := os.WriteFile(input, []byte("{\"role\":\"user\",\"content\":\"router regression\"}\n"), 0600); err != nil {
				t.Fatal(err)
			}
			open := func() slice.Store {
				t.Helper()
				s, err := slice.NewFileStore(filepath.Join(dir, "shared.db"))
				if err != nil {
					t.Fatal(err)
				}
				t.Cleanup(func() { s.(io.Closer).Close() })
				return s
			}
			p := Pipeline{Store: open(), Index: bm25.New(), Extractor: slice.NewExtractor(), Project: "demo"}
			for _, scope := range []slice.Scope{order[0], order[1], order[0]} {
				p.Scope = scope
				src, err := NewJSONLSource(input)
				if err != nil {
					t.Fatal(err)
				}
				if _, err := p.Run(src); err != nil {
					t.Fatal(err)
				}
			}
			if err := p.Store.(io.Closer).Close(); err != nil {
				t.Fatal(err)
			}
			st := open()
			for _, scope := range order {
				rows, err := st.List(scope)
				if err != nil || len(rows) != 1 {
					t.Fatalf("%s: rows=%d err=%v", scope, len(rows), err)
				}
				hits, err := p.Index.Search("router", 5, scope)
				if err != nil || len(hits) != 1 || hits[0].Slice.ID != rows[0].ID {
					t.Fatalf("%s: hits=%v err=%v, want stored ID %s", scope, hits, err, rows[0].ID)
				}
			}
		})
	}
}
