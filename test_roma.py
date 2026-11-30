import tempfile
import unittest
from pathlib import Path
import roma

class CollectorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = roma.connect(Path(self.tmp.name) / "test.sqlite")
        self.addCleanup(self.db.close)
        self.source = {"id":"mock","kind":"github","focus_delay":0,"interval":0}

    def test_focus_resume_and_deduplication(self):
        def fetch(source, query, cursor):
            return ([roma.item("https://example.com/one", "One")], "2" if cursor is None else None)
        self.assertTrue(roma.collect(self.db,"neuro",self.source,"q","focus",fetch))
        self.assertEqual(self.db.execute("SELECT cursor FROM progress").fetchone()[0],"2")
        self.assertTrue(roma.collect(self.db,"neuro",self.source,"q","focus",fetch))
        self.assertFalse(roma.collect(self.db,"neuro",self.source,"q","focus",fetch))
        self.assertEqual(self.db.execute("SELECT count(*) FROM documents").fetchone()[0],1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM evidence").fetchone()[0],1)
        self.assertEqual(self.db.execute("SELECT pages,done FROM progress").fetchone(),(2,1))

    def test_topics_share_documents_not_evidence(self):
        def fetch(*args):
            return [roma.item("https://example.com/a","A")],None
        for t in ("neuro","autonomous_ai"):
            roma.collect(self.db,t,self.source,"q","focus",fetch)
        self.assertEqual(self.db.execute("SELECT count(*) FROM documents").fetchone()[0],1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM evidence").fetchone()[0],2)

    def test_watch_always_starts_at_first_page(self):
        seen = []
        def fetch(source, query, cursor):
            seen.append(cursor)
            return [],"next"
        for _ in range(2):
            roma.collect(self.db,"neuro",self.source,"q","watch",fetch)
        self.assertEqual(seen,[None,None])

    def test_failure_does_not_advance_cursor(self):
        def fetch(*args):
            raise ValueError("bad")
        roma.collect(self.db,"neuro",self.source,"q","focus",fetch)
        self.assertEqual(self.db.execute("SELECT cursor,pages,failures FROM progress").fetchone(),(None,0,1))

    def test_invalid_links(self):
        self.assertIsNone(roma.item("file:///tmp/a","bad"))
        self.assertEqual(roma.item("https://www.youtube.com/watch?v=abc#t=10","ok")["url"],"https://www.youtube.com/watch?v=abc")

if __name__ == "__main__":
    unittest.main()
