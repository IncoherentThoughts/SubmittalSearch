"""Opening an estimate's workbook from the viewer's Estimate card: POST /api/estimating/estimates/<id>/open opens a
read-only copy of the stored upload (never the stored file, never a path from the client) in the OS default app."""
import os, shutil, stat, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_estimates_api import ApiBase  # noqa: E402
from estimating import routes  # noqa: E402
from fixtures import make_new_estimate  # noqa: E402


class OpenWorkbook(ApiBase):
    def setUp(self):
        super().setUp()
        self.opened = []
        self.saved_open = routes.OPEN
        routes.OPEN = self.opened.append

    def tearDown(self):
        routes.OPEN = self.saved_open
        for d in {os.path.dirname(p) for p in self.opened}:
            for n in os.listdir(d):
                os.chmod(os.path.join(d, n), stat.S_IREAD | stat.S_IWRITE)
            shutil.rmtree(d, ignore_errors=True)
        super().tearDown()

    def test_opens_a_read_only_copy_named_as_uploaded(self):
        data = make_new_estimate()
        code, s = self.upload('Sample estimate.xlsx', data)
        self.assertEqual(code, 201, s)
        code, out = self.req('POST', '/api/estimating/estimates/%s/open' % s['id'])
        self.assertEqual((code, out), (200, {'ok': True, 'file': 'Sample estimate.xlsx'}))
        self.assertEqual(len(self.opened), 1)
        f = self.opened[0]
        self.assertEqual(os.path.basename(f), 'Sample estimate.xlsx')
        self.assertTrue(os.path.realpath(f).startswith(os.path.realpath(tempfile.gettempdir())))
        self.assertFalse(os.access(f, os.W_OK))                        # Excel opens it read-only
        with open(f, 'rb') as fh:
            self.assertEqual(fh.read(), data)
        code, _ = self.req('POST', '/api/estimating/estimates/%s/open' % s['id'])   # again: the copy is replaced
        self.assertEqual(code, 200)

    def test_missing_workbook_and_unknown_ids(self):
        code, s = self.upload('x.xlsx', make_new_estimate())
        os.remove(os.path.join(self.lib, 'estimating', 'estimates', s['id'], 'source.xlsx'))
        code, out = self.req('POST', '/api/estimating/estimates/%s/open' % s['id'])
        self.assertEqual((code, out['error']), (404, 'no-file'))
        for bad in ('0123456789abcdef', '..', 'not-an-id'):
            code, out = self.req('POST', '/api/estimating/estimates/%s/open' % bad)
            self.assertEqual(code, 404)
        self.assertEqual(self.opened, [])


if __name__ == '__main__':
    unittest.main()
