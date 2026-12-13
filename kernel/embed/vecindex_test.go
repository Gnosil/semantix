package embed

import (
	"slices"
	"testing"
)

func TestVectorIndexBreaksTiesBeforeTruncation(t *testing.T) {
	for _, ids := range [][]string{{"a", "b", "c", "d"}, {"d", "c", "b", "a"}} {
		idx := NewVectorIndex()
		for _, id := range ids {
			idx.Insert(id, []float32{0, 1})
		}
		idx.Insert("z", []float32{1, 0})
		for _, tc := range []struct {
			query []float32
			want  []Hit
		}{
			{[]float32{0, 1}, []Hit{{"a", 1}}},
			{[]float32{0, 1}, []Hit{{"a", 1}, {"b", 1}, {"c", 1}}},
			// An untied leader must beat lexicographically smaller IDs.
			{[]float32{1, 0}, []Hit{{"z", 1}, {"a", 0}, {"b", 0}}},
		} {
			for i := 0; i < 32; i++ {
				if got := idx.Search(tc.query, len(tc.want)); !slices.Equal(got, tc.want) {
					t.Fatalf("insertion order %v: got %v, want %v", ids, got, tc.want)
				}
			}
		}
	}
}
