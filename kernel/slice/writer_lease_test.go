package slice

import (
	"errors"
	"path/filepath"
	"testing"
)

func TestStaleHandleCannotReplaceNewJournal(t *testing.T) {
	path := filepath.Join(t.TempDir(), "shared.db")
	a, b := reopen(t, path), reopen(t, path)
	if err := a.Put(&Slice{ID: "left"}); err != nil {
		t.Fatal(err)
	}
	closeTestStore(a)
	if err := b.Put(&Slice{ID: "right"}); !errors.Is(err, ErrStoreBusy) {
		t.Fatalf("stale writer: %v", err)
	}
	// A stale handle must release the lock even if it stays open.
	fresh := reopen(t, path)
	if err := fresh.Put(&Slice{ID: "right"}); err != nil {
		t.Fatal(err)
	}
	closeTestStore(fresh)
	got, err := reopen(t, path).ListAll()
	if err != nil || len(got) != 2 || got[0].ID != "left" || got[1].ID != "right" {
		t.Fatalf("after reopen: %v, %v", got, err)
	}
}

func TestWriterLeaseProtectsAllMutations(t *testing.T) {
	path := filepath.Join(t.TempDir(), "shared.db")
	a := reopen(t, path).(*fileStore)
	if err := a.Put(&Slice{ID: "x", CreatedAt: 1}); err != nil {
		t.Fatal(err)
	}
	b := reopen(t, path).(*fileStore)
	if got, err := b.Get("x"); err != nil || got == nil {
		t.Fatalf("reader: %v, %v", got, err)
	}
	checkBusy := func() {
		t.Helper()
		for name, op := range map[string]func() error{
			"put":     func() error { return b.Put(&Slice{ID: "y"}) },
			"delete":  func() error { return b.Delete("x") },
			"stats":   func() error { return b.UpdateStats("x", SliceStats{Hits: 1}) },
			"batch":   func() error { return b.UpdateStatsBatch(map[string]SliceStats{"x": {Hits: 1}}) },
			"compact": b.Compact,
			"gc":      func() error { _, err := GC(b, GCOptions{RetentionDays: 1, Now: 200000}); return err },
			"rescore": func() error {
				return b.CompactWith(func(items []*Slice) []*Slice {
					t.Fatal("ran callback against stale snapshot")
					return items
				})
			},
		} {
			if err := op(); !errors.Is(err, ErrStoreBusy) {
				t.Errorf("%s: %v, want ErrStoreBusy", name, err)
			}
		}
	}
	checkBusy()
	if err := a.UpdateStats("x", SliceStats{Hits: 3}); err != nil {
		t.Fatal(err)
	}
	closeTestStore(a)
	checkBusy() // journal grew while b was open
	fresh := reopen(t, path).(*fileStore)
	reader := reopen(t, path)
	if err := fresh.Compact(); err != nil {
		t.Fatal(err)
	}
	closeTestStore(fresh)
	if err := reader.Delete("x"); !errors.Is(err, ErrStoreBusy) {
		t.Fatalf("writer after rotation: %v", err)
	}
	if got, err := reopen(t, path).Get("x"); err != nil || got == nil || got.Stats.Hits != 3 {
		t.Fatalf("lost update: %+v, %v", got, err)
	}
}
