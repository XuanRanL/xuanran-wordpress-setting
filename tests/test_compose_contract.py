"""Offline checks for the template's image and readiness contracts."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


def service_block(name):
    document = (ROOT/'docker-compose.yml').read_text()
    return re.search(r'^  ' + name + r':\n(.*?)(?=^  \w+:|\Z)',
                     document, re.MULTILINE | re.DOTALL).group(1)


class ComposeContractTests(unittest.TestCase):
    def test_runtime_images_are_digest_pinned_without_version_change(self):
        for service, tag in [('nginx', 'nginx:1.30.9-alpine'),
                             ('db', 'mysql:8.4.13.1'), ('redis', 'redis:8.10.5-alpine3.23')]:
            image = re.search(r'^    image: (\S+)$', service_block(service), re.MULTILINE).group(1)
            self.assertRegex(image, '^' + re.escape(tag) + r'@sha256:[0-9a-f]{64}$')

    def test_nginx_timeout_covers_both_sequential_http_probes(self):
        block = service_block('nginx')
        probes = [int(value) for value in re.findall(r'wget -T (\d+)', block)]
        self.assertEqual(len(probes), 2)
        timeout = int(re.search(r'^      timeout: (\d+)s$', block, re.MULTILINE).group(1))
        self.assertGreaterEqual(timeout, sum(probes) + 2)


class PhpFpmPoolContractTests(unittest.TestCase):
    def test_query_string_never_reaches_argv(self):
        pool = (ROOT/'php/www.conf').read_text(encoding='utf-8')
        self.assertRegex(pool, r'(?m)^php_admin_flag\[register_argc_argv\] = off$')


class WordPressSettingsContractTests(unittest.TestCase):
    def test_code_editor_is_off_while_installs_and_updates_stay_possible(self):
        document = (ROOT/'docker-compose.yml').read_text()
        self.assertIn("define('DISALLOW_FILE_EDIT', true);", service_block('wordpress'))
        # The owner updates plugins in wp-admin: the constant that blocks installs and updates is never defined.
        self.assertNotRegex(document, r"define\(\s*'DISALLOW_FILE_MODS'")

    def test_core_installs_only_minor_releases_by_itself(self):
        self.assertIn("define('WP_AUTO_UPDATE_CORE', 'minor');", service_block('wordpress'))

    def test_settings_block_has_each_constant_once(self):
        block = service_block('wordpress')
        for name in ['DISALLOW_FILE_EDIT', 'WP_AUTO_UPDATE_CORE', 'DISABLE_WP_CRON']:
            self.assertEqual(len(re.findall(r"define\('" + name + "'", block)), 1, name)


class MysqlDurabilityContractTests(unittest.TestCase):
    def test_every_commit_is_flushed_unless_the_host_sets_otherwise(self):
        self.assertRegex(service_block('db'),
                         r'(?m)^      - --innodb-flush-log-at-trx-commit=\$\{MYSQL_FLUSH_LOG_AT_TRX_COMMIT:-1\}$')
        self.assertIn('MYSQL_FLUSH_LOG_AT_TRX_COMMIT', (ROOT/'.env.example').read_text())


def ini_values(name):
    values = {}
    for line in (ROOT/'php'/name).read_text().splitlines():
        line = line.split(';', 1)[0].strip()
        if '=' in line:
            key, value = (part.strip() for part in line.split('=', 1))
            values[key] = value
    return values


class PhpRuntimeContractTests(unittest.TestCase):
    def test_opcache_is_sized_for_woocommerce_multilingual_stacks(self):
        opcache = ini_values('opcache.ini')
        memory = int(opcache['opcache.memory_consumption'])
        interned = int(opcache['opcache.interned_strings_buffer'])
        self.assertGreaterEqual(memory, 512)
        self.assertEqual(interned, 128)
        # interned strings are carved out of memory_consumption: scripts keep at least half
        self.assertLessEqual(interned * 2, memory)
        self.assertGreaterEqual(int(opcache['opcache.max_accelerated_files']), 20000)

    def test_opcache_keeps_timestamp_validation_and_jit_off(self):
        opcache = ini_values('opcache.ini')
        self.assertEqual((opcache['opcache.validate_timestamps'], opcache['opcache.revalidate_freq']), ('1', '60'))
        self.assertEqual((opcache['opcache.jit'], opcache['opcache.jit_buffer_size']), ('0', '0'))
