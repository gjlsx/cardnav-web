"""Publish boundary and failure-path regressions; no remote or database writes."""
import contextlib
import io
import json
import os
import shlex
import shutil
import stat
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts.deploy import publish_ai_lovemoney as publish
from scripts.deploy import restore_remote_mysql as restore

PUBLIC_TABLES = {
    'public_snapshot_entries', 'reference_data_sources', 'shop_sites', 'shop_products',
    'catalog_products', 'catalog_plan_models', 'shop_site_model_coverage',
    'gateway_sites', 'gateway_model_prices', 'gateway_model_coverage',
    'official_prices', 'model_leaderboards',
}


class FakeSftp:
    def __init__(self):
        self.removed = []
        self.uploads = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def put(self, source, destination):
        self.uploads.append(destination)

    def listdir_attr(self, directory):
        regular = stat.S_IFREG | 0o600
        return [
            SimpleNamespace(filename='ai.lovemoney.live-20260903-010000.tar.gz', st_mtime=1, st_mode=regular),
            SimpleNamespace(filename='ai.lovemoney.live-20261005-010000.tar.gz', st_mtime=2, st_mode=regular),
            SimpleNamespace(filename='ailovemoney-20260903-010000.sql.gz', st_mtime=1, st_mode=regular),
            SimpleNamespace(filename='ailovemoney-20261005-010000.sql.gz', st_mtime=2, st_mode=regular),
            SimpleNamespace(filename='ailovemoney-20260830-010000.sql', st_mtime=0, st_mode=regular),
            SimpleNamespace(filename='unrelated.tar.gz', st_mtime=0, st_mode=regular),
            SimpleNamespace(filename='ailovemoney-20260801-010000.sql.gz', st_mtime=0, st_mode=stat.S_IFLNK),
        ]

    def remove(self, path):
        self.removed.append(path)


class PublishTests(unittest.TestCase):
    def run_publish(self, failure=None):
        sftp = FakeSftp()
        if failure == 'upload':
            sftp.put = Mock(side_effect=RuntimeError('simulated failure'))
        client = SimpleNamespace(open_sftp=lambda: sftp, close=lambda: None)
        commands = []

        class Session:
            def __init__(self, *args):
                pass

            def run(self, command, **kwargs):
                commands.append(command)
                if failure and failure != 'upload' and failure in command:
                    raise RuntimeError('simulated failure')
                return ''

        def create_file(path):
            path.write_bytes(b'public data only')

        output = io.StringIO()
        with patch.object(publish, 'pack_dist', create_file), patch.object(publish, 'export_sql', create_file), \
             patch.object(publish, 'load_remote_mysql_password', return_value='test-only'), \
             patch.object(publish, 'connect_with_retry', return_value=client), \
             patch.object(publish, 'Session', Session), contextlib.redirect_stdout(output):
            if failure:
                with self.assertRaisesRegex(RuntimeError, 'simulated failure'):
                    publish.main()
            else:
                self.assertEqual(publish.main(), 0)
        self.output = output.getvalue()
        return commands, sftp

    def test_public_export_selection_is_explicit_and_contains_no_local_tables(self):
        result = subprocess.run(
            ['powershell', '-NoProfile', '-File', str(publish.EXPORT_SCRIPT), '-Preview'],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        preview = json.loads(result.stdout)
        self.assertEqual(set(preview['tables']), PUBLIC_TABLES)
        self.assertNotIn('--databases', preview['selection'])
        self.assertNotIn('--routines', preview['selection'])
        self.assertNotIn('--events', preview['selection'])
        self.assertIn('--skip-triggers', preview['selection'])
        self.assertIn('--no-create-info', preview['selection'])
        self.assertIn('--replace', preview['selection'])
        self.assertIn('--complete-insert', preview['selection'])
        self.assertIn('--skip-add-locks', preview['selection'])
        self.assertIn('--skip-disable-keys', preview['selection'])
        self.assertEqual(set(preview['replace_tables']), PUBLIC_TABLES - {'gateway_sites', 'shop_sites'})

    def test_local_backup_remains_complete(self):
        result = subprocess.run(
            ['powershell', '-NoProfile', '-File', str(publish.EXPORT_SCRIPT), '-Scope', 'local-backup', '-Preview'],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        preview = json.loads(result.stdout)
        self.assertIn('--databases', preview['selection'])
        self.assertIn('--routines', preview['selection'])
        self.assertIn('--events', preview['selection'])
        self.assertNotIn('--no-create-info', preview['selection'])
        self.assertNotIn('--replace', preview['selection'])

    def test_publish_requests_public_export(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'public.sql'

            def run(args, **kwargs):
                target.write_bytes(b'public data only')
                self.assertIn('-Scope', args)
                self.assertEqual(args[args.index('-Scope') + 1], 'public-runtime')

            with patch.object(publish, 'load_dotenv', return_value={}), patch.object(publish.subprocess, 'run', side_effect=run):
                publish.export_sql(target)

    def test_pack_rejects_local_public_urls_before_touching_archive(self):
        for filename, host in (
            ('robots.txt', '127.0.0.1:3101'), ('sitemap.xml', 'localhost'),
            ('sitemap-static.xml', 'localhost:3101'), ('llms.txt', '127.0.0.1'),
            ('en/sponsor/index.html', 'LOCALHOST:8080'),
        ):
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                entry = root / 'dist/server/entry.mjs'
                entry.parent.mkdir(parents=True)
                entry.touch()
                page = root / 'dist/client' / filename
                page.parent.mkdir(parents=True)
                page.write_text(f'公开网址 http://{host}/sponsor', encoding='utf-8')
                archive = root / 'dist.tar.gz'
                archive.write_bytes(b'previous')
                with patch.object(publish, 'ROOT', root), \
                     patch.object(publish.subprocess, 'run', side_effect=lambda *a, **kw: archive.touch()) as tar:
                    with self.assertRaisesRegex(ValueError, 'PUBLIC_SITE_URL') as error:
                        publish.pack_dist(archive)
                    self.assertIn(page.name, str(error.exception))
                    tar.assert_not_called()
                self.assertEqual(archive.read_bytes(), b'previous')

    def test_pack_accepts_public_urls_and_server_only_builds(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            entry = root / 'dist/server/entry.mjs'
            entry.parent.mkdir(parents=True)
            entry.touch()
            archive = root / 'dist.tar.gz'
            with patch.object(publish, 'ROOT', root), \
                 patch.object(publish.subprocess, 'run', side_effect=lambda *a, **kw: archive.touch()) as tar:
                publish.pack_dist(archive)
                page = root / 'dist/client/sponsor/index.html'
                page.parent.mkdir(parents=True)
                page.write_text('赞助 https://aigate.live/sponsor', encoding='utf-8')
                (page.parent / 'image.png').write_bytes(b'\xff\xfe')
                publish.pack_dist(archive)
                self.assertEqual(tar.call_count, 2)

    def test_origin_probes_verify_aigate_tls_and_legacy_redirects_without_likeshop(self):
        commands, _ = self.run_publish()
        probes = [command for command in commands if 'curl ' in command]
        for host, status in (('aigate.live', 200), ('ai.lovemoney.live', 308)):
            for target in (f"-H 'Host: {host}' http://127.0.0.1/", f'--resolve {host}:443:127.0.0.1 https://{host}/'):
                command, = [cmd for cmd in probes if f'{target})' in cmd]
                self.assertNotRegex(command, r'(?:^|\s)(?:--insecure|-[a-zA-Z]*k[a-zA-Z]*)(?:\s|$)')
                self.assertIn(f'test "$code" = {status}', command)
        for path in ('shops', 'llm-gateway', 'official-price', 'model-leaderboard', 'guide'):
            self.assertTrue(any(f'https://ai.lovemoney.live/{path}' in cmd and '%{size_download}' in cmd for cmd in probes))
        for token in ('8086', '8090', '8095', 'dtch.yg2022.top'):
            self.assertFalse(any(token in command for command in commands), token)
        listeners = [command for command in commands if command.startswith('ss -lntp')]
        self.assertEqual(listeners, ["ss -lntp | grep -E ':80|:443|:3101' || true"])

    def test_aigate_tls_failure_prevents_pruning_backups_and_reporting_success(self):
        commands, sftp = self.run_publish('--resolve aigate.live:443:127.0.0.1')
        self.assertEqual(sftp.removed, [])
        self.assertNotIn('[done]', self.output)
        self.assertTrue(commands[-1].startswith('rm -rf -- /tmp/ailovemoney-publish-'))

    def test_dist_install_removes_obsolete_pages_and_preserves_site_environment(self):
        tar = shutil.which('tar')
        if os.name == 'nt':
            tar = str(Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Git/usr/bin/tar.exe')
        if not tar or not Path(tar).exists():
            self.skipTest('GNU tar required for the production extraction regression')
        commands, _ = self.run_publish()
        install = next(command for command in commands if command.startswith('tar ') and '/dist.tar.gz' in command)
        args = shlex.split(install)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'site'
            stale = target / 'dist/client/ru/guide/index.html'
            stale.parent.mkdir(parents=True)
            stale.write_text('obsolete Russian page')
            environment = target / '.env'
            environment.write_text('preserve-server-environment')
            entry = root / 'new/dist/server/entry.mjs'
            entry.parent.mkdir(parents=True)
            entry.write_text('new entry')
            archive = root / 'dist.tar.gz'
            with tarfile.open(archive, 'w:gz') as bundle:
                bundle.add(root / 'new/dist', arcname='dist')
            args[0] = tar
            args = [archive.name if arg.endswith('/dist.tar.gz') else arg for arg in args]
            args[args.index('-C') + 1] = target.name
            env = {**os.environ, 'PATH': str(Path(tar).parent) + os.pathsep + os.environ.get('PATH', '')}
            result = subprocess.run(args, cwd=root, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(stale.exists(), 'removed routes must not survive the next deployment')
            self.assertEqual((target / 'dist/server/entry.mjs').read_text(), 'new entry')
            self.assertEqual(environment.read_text(), 'preserve-server-environment')

    def test_failure_cleans_uploaded_files_without_pruning_backups(self):
        commands, sftp = self.run_publish('mysql --host=127.0.0.1 --port=3306 --user=root --default-character-set')
        self.assertTrue(any(command.startswith('rm -rf -- /tmp/ailovemoney-publish-') for command in commands))
        self.assertEqual(sftp.removed, [])

    def test_partial_upload_is_cleaned_without_pruning_backups(self):
        commands, sftp = self.run_publish('upload')
        self.assertTrue(any(command.startswith('rm -rf -- /tmp/ailovemoney-publish-') for command in commands))
        self.assertEqual(sftp.removed, [])

    def test_backup_failure_prevents_import_and_keeps_previous_backups(self):
        commands, sftp = self.run_publish('gzip -t')
        self.assertTrue(any(command.startswith('rm -rf -- /tmp/ailovemoney-publish-') for command in commands))
        self.assertFalse(any('ailovemoney <' in command for command in commands))
        self.assertEqual(sftp.removed, [])

    def test_cleanup_failure_cannot_report_completion(self):
        self.run_publish('rm -rf --')
        self.assertNotIn('[done]', self.output)

    def test_success_compresses_backup_and_preserves_newest_and_unrelated_files(self):
        commands, sftp = self.run_publish()
        self.assertFalse(any('/tmp/ai-page.html' in command for command in commands))
        self.assertTrue(any('gzip -9' in command and 'pipefail' in command for command in commands))
        self.assertTrue(any('gzip -t' in command for command in commands))
        self.assertTrue(any('ailovemoney <' in command for command in commands))
        self.assertEqual(set(sftp.removed), {
            publish.BACKUP_DIR + '/ai.lovemoney.live-20260903-010000.tar.gz',
            publish.BACKUP_DIR + '/ailovemoney-20260903-010000.sql.gz',
            publish.BACKUP_DIR + '/ailovemoney-20260830-010000.sql',
        })


class RestoreTests(unittest.TestCase):
    def test_invalid_timestamp_is_rejected_before_loading_credentials(self):
        with patch.object(restore.sys, 'argv', ['restore', '../other']), \
             patch.object(restore, 'load_remote_mysql_password') as credentials, \
             patch.object(restore, 'connect') as connect, patch.object(restore, 'Session'):
            with self.assertRaises(ValueError):
                restore.main()
            credentials.assert_not_called()
            connect.assert_not_called()

    def test_restore_validates_compressed_backup_and_propagates_pipeline_failures(self):
        commands = []
        client = SimpleNamespace(close=lambda: None)

        class Session:
            def __init__(self, *args):
                pass

            def run(self, command, **kwargs):
                commands.append(command)
                return ''

        with patch.object(restore.sys, 'argv', ['restore', '20261005-010000']), \
             patch.object(restore, 'load_remote_mysql_password', return_value='test-only'), \
             patch.object(restore, 'connect', return_value=client), patch.object(restore, 'Session', Session):
            self.assertEqual(restore.main(), 0)
        self.assertTrue(any('gzip -t' in command for command in commands))
        self.assertTrue(any('gzip -dc' in command and 'pipefail' in command for command in commands))


if __name__ == '__main__':
    unittest.main()
