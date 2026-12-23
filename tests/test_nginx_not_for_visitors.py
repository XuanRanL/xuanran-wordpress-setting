"""Copies, exports, logs and version notes are not handed to visitors (2026-12-23).

nginx gives PHP only names that END in .php, so uploads/x.php.20261012 went out as readable source on a live store;
exports and backup logs beside it had names a stranger can guess. The rule must not touch pages, assets or PHP that runs."""
import pathlib
import re
import unittest

CONF = pathlib.Path(__file__).resolve().parents[1] / 'nginx' / 'conf.d' / 'wordpress.conf'


class NotForVisitors(unittest.TestCase):
    def setUp(self):
        text = CONF.read_text(encoding='utf-8')
        self.rules = [re.compile(p, re.I) for p in re.findall(r'location ~\* (\S+) \{ (?:deny all|return 404);', text)]

    def closed(self, path):
        return any(rule.search(path) for rule in self.rules)

    def test_copies_exports_and_notes_are_closed(self):
        for path in ('/wp-content/uploads/a/x.php', '/wp-content/uploads/x.php.20261012', '/wp-content/mu-plugins/y.php.bak', '/readme.html',
                     '/license.txt', '/wp-config-sample.php', '/conf/imagify.conf', '/wp-content/wpvividbackups/wpvivid_log/a_log.txt',
                     '/wp-content/webtoffee_export/products.csv', '/wp-content/mu-plugins/site.json'):
            self.assertTrue(self.closed(path), path)

    def test_pages_assets_and_running_php_stay_open(self):
        for path in ('/', '/index.php', '/wp-login.php', '/wp-cron.php', '/wp-admin/admin-ajax.php', '/conf-room-tables/', '/license-plate-frames/',
                     '/wp-content/mu-plugins/site-surface.css', '/wp-content/uploads/2026/10/photo.jpg', '/wp-content/uploads/2026/10/price-list.pdf'):
            self.assertFalse(self.closed(path), path)


if __name__ == '__main__':
    unittest.main()
