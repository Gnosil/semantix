package slice

import (
	"errors"
	"os"
	"path/filepath"
)

// ErrStoreBusy signals a conflicting writer or maintenance lease, or an
// outdated snapshot. Close the handle and reopen before retrying a write.
var ErrStoreBusy = errors.New("slice: store busy or snapshot out of date; close conflicting handles and reopen")

func canonicalStorePath(path string) (string, error) {
	abs, err := filepath.Abs(path)
	if err != nil {
		return "", err
	}
	if resolved, err := filepath.EvalSymlinks(abs); err == nil {
		return resolved, nil
	} else if !os.IsNotExist(err) {
		return "", err
	}
	parent, err := filepath.EvalSymlinks(filepath.Dir(abs))
	if err != nil {
		return "", err
	}
	return filepath.Join(parent, filepath.Base(abs)), nil
}

func lockStore(path string, exclusive, create bool) (*os.File, error) {
	return lockSidecar(path+".maintenance.lock", exclusive, create)
}

// Keep both lock files stable across compactions and process exits.
func lockSidecar(path string, exclusive, create bool) (*os.File, error) {
	flags := os.O_RDONLY
	if create {
		flags = os.O_CREATE | os.O_RDWR
	}
	f, err := os.OpenFile(path, flags, 0o600)
	if err != nil {
		return nil, err
	}
	if err := lockStoreFile(f, exclusive); err != nil {
		f.Close()
		return nil, err
	}
	return f, nil
}

// The base is replaced on compaction, and the journal is either appended
// to or replaced. Check both under the writer lease, including a journal
// that did not exist when this handle loaded its snapshot.
func checkSnapshotFile(path string, before os.FileInfo) error {
	after, err := os.Stat(path)
	if os.IsNotExist(err) {
		if before == nil {
			return nil
		}
		return ErrStoreBusy
	}
	if err != nil {
		return err
	}
	if before == nil || !os.SameFile(before, after) || before.Size() != after.Size() ||
		!before.ModTime().Equal(after.ModTime()) {
		return ErrStoreBusy
	}
	return nil
}

func (s *fileStore) lockSnapshot() (*os.File, error) {
	lock, err := lockSidecar(s.path+".writer.lock", true, true)
	if err != nil {
		return nil, err
	}
	if err = checkSnapshotFile(s.path, s.baseInfo); err == nil {
		err = checkSnapshotFile(s.journalPath(), s.journalInfo)
	}
	if err != nil {
		lock.Close()
		return nil, err
	}
	return lock, nil
}

// lockForWrite returns with mu held on success. Validate once per writer,
// before consulting entries, computing deltas or invoking a rescore hook.
func (s *fileStore) lockForWrite() error {
	s.mu.Lock()
	if s.closed {
		s.mu.Unlock()
		return os.ErrClosed
	}
	if s.writer != nil {
		return nil
	}
	lock, err := s.lockSnapshot()
	if err == nil && s.journalInfo != nil {
		if err = s.reopenJournalLocked(); err != nil {
			lock.Close()
		}
	}
	if err != nil {
		s.mu.Unlock()
		return err
	}
	s.writer = lock
	return nil
}
