package slice

import (
	"bytes"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestPutRejectsUnreadableReplacement(t *testing.T) {
	path := filepath.Join(t.TempDir(), "db")
	s := reopen(t, path)
	item := &Slice{ID: "one", Scope: Project, Type: Context, Content: bytes.Repeat([]byte{'a'}, 1<<20)}
	if err := s.Put(item); err != nil {
		t.Fatal(err)
	}
	raw, err := os.ReadFile(path + ".journal")
	if err != nil {
		t.Fatal(err)
	}
	large := *item
	large.Content = bytes.Repeat([]byte{'b'}, 6<<20)
	if err := s.Put(&large); !errors.Is(err, ErrRecordTooLarge) {
		t.Fatalf("oversize Put: %v", err)
	}
	if after, err := os.ReadFile(path + ".journal"); err != nil || !bytes.Equal(after, raw) {
		t.Fatalf("failed Put changed journal: %v", err)
	}
	check := func(st Store) {
		t.Helper()
		got, err := st.Get(item.ID)
		if err != nil || got == nil || !bytes.Equal(got.Content, item.Content) {
			t.Fatalf("lost original: %v", err)
		}
	}
	check(s)
	closeTestStore(s)
	check(reopen(t, path))
}

func TestJournalSizeIncludesNewline(t *testing.T) {
	path := filepath.Join(t.TempDir(), "db")
	s := reopen(t, path)
	item := &Slice{ID: "boundary", Scope: Project, Type: Prompt}
	b, err := json.Marshal(journalRecord{Op: "put", S: dtoFromEntry(entryFromSlice(item))})
	if err != nil {
		t.Fatal(err)
	}
	// TaskType is always present, so each ASCII byte adds exactly one byte.
	item.Meta.TaskType = strings.Repeat("x", maxImportLine-len(b)-1)
	if err := s.Put(item); err != nil {
		t.Fatalf("exactly at limit: %v", err)
	}
	larger := *item
	larger.Meta.TaskType += "x"
	if err := s.Put(&larger); !errors.Is(err, ErrRecordTooLarge) {
		t.Fatalf("limit + 1: %v", err)
	}
	closeTestStore(s)
	got, err := reopen(t, path).Get(item.ID)
	if err != nil || got == nil || got.Meta.TaskType != item.Meta.TaskType {
		t.Fatalf("round trip at limit: %v", err)
	}
}

func TestOversizeCompactionLeavesStoreIntact(t *testing.T) {
	path := filepath.Join(t.TempDir(), "db")
	s := reopen(t, path).(*fileStore)
	if err := s.Put(&Slice{ID: "keep", Type: Prompt, Content: []byte("original")}); err != nil {
		t.Fatal(err)
	}
	err := s.CompactWith(func(items []*Slice) []*Slice {
		items[0].Meta.TaskType = strings.Repeat("x", maxImportLine)
		return items
	})
	if !errors.Is(err, ErrRecordTooLarge) {
		t.Fatalf("oversize CompactWith: %v", err)
	}
	if err := s.Compact(); err != nil {
		t.Fatal(err)
	}
	closeTestStore(s)
	got, err := reopen(t, path).Get("keep")
	if err != nil || got == nil || got.Meta.TaskType != "" || string(got.Content) != "original" {
		t.Fatalf("lost original on compaction: %v", err)
	}
}
