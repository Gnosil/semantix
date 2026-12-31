package slice

import (
	"path/filepath"
	"testing"
)

func TestPutExtractionRespectsEvidenceBoundaries(t *testing.T) {
	s := reopen(t, filepath.Join(t.TempDir(), "db")).(*fileStore)
	old := &Slice{ID: "key", Type: Prompt, Scope: Project, Content: []byte("text"), Stats: SliceStats{Hits: 3}, Meta: SliceMeta{Origin: OriginSessionAuto, SourceSession: "old"}}
	for name, change := range map[string]func(*Slice){
		"origin":       func(v *Slice) { v.Meta.Origin = OriginImport },
		"scope":        func(v *Slice) { v.Scope = User },
		"revision":     func(v *Slice) { v.Meta.BaseCommit = "other" },
		"verification": func(v *Slice) { v.Meta.ResultStatus = ResultStatusVerified },
		"dependencies": func(v *Slice) { v.Meta.Deps = map[string]string{"x": "changed"} },
		"content":      func(v *Slice) { v.Content = []byte("different") },
		"ordinary Put": nil,
	} {
		t.Run(name, func(t *testing.T) {
			if err := s.Put(old); err != nil {
				t.Fatal(err)
			}
			next := *old
			next.Meta.SourceSession = "new"
			next.Stats = SliceStats{}
			put := s.Put
			if change != nil {
				change(&next)
				put = s.PutExtraction
			}
			if err := put(&next); err != nil {
				t.Fatal(err)
			}
			got, err := s.Get(old.ID)
			if err != nil || got == nil || got.Stats.Hits != 0 || len(got.Meta.SourceSessions) != 0 {
				t.Fatalf("inherited history: %+v, %v", got, err)
			}
		})
	}
}
