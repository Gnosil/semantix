package slice

import "testing"

func TestExtractionScopeUsesAdmittedLocalIdentity(t *testing.T) {
	for _, typ := range []SliceType{ToolPattern, Result} {
		item := newSlice(typ, Session, []byte("same"), SliceMeta{})
		SetExtractionScope(item, User)
		if item.Scope != Project || item.ID != sliceID(item.Content, typ, Project) {
			t.Fatalf("%s: got %s %s, want project identity", typ, item.Scope, item.ID)
		}
	}
	custom := &Slice{ID: "external", Type: Prompt, Scope: Project, Content: []byte("same")}
	SetExtractionScope(custom, User)
	if custom.Scope != User || custom.ID != "external" {
		t.Fatalf("changed custom identity: %+v", custom)
	}
}
