"""Opt-in real MySQL regression; imports only into session TEMPORARY tables.

PowerShell: $env:CARDNAV_DEPLOY_MYSQL_TEST='1'; python -B -m unittest discover -s scripts/deploy/tests -v
"""
import os
import re
import tempfile
import unittest
from pathlib import Path

from scripts.crawlee_collection.cli import load_dotenv
from scripts.collection.collection_lib.repository import CollectionRepository, open_local_connection
from scripts.deploy.publish_ai_lovemoney import export_sql
from test_publish_boundaries import PUBLIC_TABLES


@unittest.skipUnless(os.environ.get('CARDNAV_DEPLOY_MYSQL_TEST') == '1', 'opt-in local TEMPORARY table test')
class PublicSnapshotMySqlTests(unittest.TestCase):
    def test_real_dump_handles_changed_ids_retry_and_rollback_without_touching_raw(self):
        load_dotenv()
        with tempfile.TemporaryDirectory(prefix='public-mysql-regression-') as directory:
            path = Path(directory) / 'public.sql'
            export_sql(path)
            sql = path.read_text(encoding='utf8')
        self.assertIsNone(re.search(r'(?im)^\s*(?:DROP|CREATE|TRUNCATE|ALTER|USE)\b|ALTER TABLE', sql), 'dump contains DDL')
        statements = []
        pending = ''
        for line in sql.splitlines():
            if not line.strip() or line.startswith('--'):
                continue
            pending += line + '\n'
            if line.rstrip().endswith(';'):
                statements.append(pending.strip())
                pending = ''
        self.assertEqual(pending, '')
        self.assertEqual(statements[0], 'START TRANSACTION;')
        self.assertEqual(statements[-1], 'COMMIT;')
        deletes = set(re.findall(r'(?m)^DELETE FROM `([^`]+)`;', sql))
        self.assertEqual(deletes, PUBLIC_TABLES - {'gateway_sites', 'shop_sites'})

        connection = open_local_connection()
        repository = CollectionRepository(connection)
        def execute_dump_statement(statement):
            with connection.cursor() as cursor:
                cursor.execute(statement)
        try:
            expected = {table: repository.query('SELECT COUNT(*) AS n FROM `' + table + '`')[0]['n'] for table in PUBLIC_TABLES}
            raw_before = repository.query('SELECT COUNT(*) AS n FROM collection_raw_records')[0]['n']
            snapshot_hashes = repository.query('SELECT `key`,SHA2(payload,256) AS hash FROM public_snapshot_entries ORDER BY `key`')
            fixtures = {table: repository.query('SELECT * FROM `' + table + '` LIMIT 1')[0]
                        for table in ('gateway_sites', 'shop_sites', 'gateway_model_prices')}
            definitions = {table: repository.query('SHOW CREATE TABLE `' + table + '`')[0]['Create Table'] for table in PUBLIC_TABLES}
            # All production table names are shadowed in this session before any import.
            for table in PUBLIC_TABLES:
                repository.execute(definitions[table].replace('CREATE TABLE', 'CREATE TEMPORARY TABLE', 1))
            for table, row in fixtures.items():
                row = dict(row)
                if table == 'gateway_sites':
                    row.update(site_id='f' * 64, url='https://gateway-publish-test.invalid', slug='publish-temp-fixture')
                elif table == 'shop_sites':
                    row.update(id='e' * 64, url='https://shop-publish-test.invalid')
                else:
                    row['id'] = 900000000
                cols = ','.join('`' + col + '`' for col in row)
                placeholders = ','.join(['%s'] * len(row))
                repository.execute('INSERT INTO `' + table + '` (' + cols + ') VALUES (' + placeholders + ')', tuple(row.values()))
            connection.commit()
            baseline = {table: repository.query('SELECT COUNT(*) AS n FROM `' + table + '`')[0]['n'] for table in PUBLIC_TABLES}
            for statement in statements[:-1]:
                execute_dump_statement(statement)
            with self.assertRaises(Exception):
                repository.execute('INSERT INTO gateway_model_prices (nonexistent_column) VALUES (1)')
            connection.rollback()
            self.assertEqual({table: repository.query('SELECT COUNT(*) AS n FROM `' + table + '`')[0]['n'] for table in PUBLIC_TABLES}, baseline)
            for attempt in range(2):
                for statement in statements:
                    execute_dump_statement(statement)
                counts = {table: repository.query('SELECT COUNT(*) AS n FROM `' + table + '`')[0]['n'] for table in PUBLIC_TABLES}
                self.assertEqual(counts, {table: count + int(table in {'gateway_sites', 'shop_sites'}) for table, count in expected.items()}, attempt)
                self.assertEqual(repository.query('SELECT COUNT(*) AS n FROM gateway_model_prices WHERE id=900000000')[0]['n'], 0)
                self.assertEqual(repository.query('SELECT url FROM gateway_sites WHERE site_id=%s', ('f' * 64,))[0]['url'], 'https://gateway-publish-test.invalid')
                self.assertEqual(repository.query('SELECT url FROM shop_sites WHERE id=%s', ('e' * 64,))[0]['url'], 'https://shop-publish-test.invalid')
                self.assertEqual(repository.query('SELECT `key`,SHA2(payload,256) AS hash FROM public_snapshot_entries ORDER BY `key`'), snapshot_hashes)
            self.assertEqual(repository.query('SELECT COUNT(*) AS n FROM collection_raw_records')[0]['n'], raw_before)
        finally:
            connection.rollback()
            connection.close()
