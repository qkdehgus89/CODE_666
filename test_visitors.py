import ast
import pathlib
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace


class VisitorTests(unittest.TestCase):
    def test_backfill_history_and_daily_refresh(self):
        tree = ast.parse(pathlib.Path(__file__).with_name('main.py').read_text(encoding='utf-8'))
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in
                     {'init_visitor_db', 'track_visitor', 'refresh_visitor_names_daily'}]
        with tempfile.TemporaryDirectory() as directory:
            def db():
                conn = sqlite3.connect(str(pathlib.Path(directory) / 'test.db'))
                conn.row_factory = sqlite3.Row
                return conn

            with db() as conn:
                conn.executescript('''
                    CREATE TABLE system_flags(key TEXT PRIMARY KEY,value TEXT);
                    CREATE TABLE users(user_id TEXT,user_name TEXT,updated_at TEXT);
                    CREATE TABLE deleted_users(original_user_id TEXT,user_name TEXT,deleted_at TEXT,id INTEGER);
                    CREATE TABLE chat_logs(user_id TEXT,user_name TEXT,created_at TEXT);
                    INSERT INTO users VALUES('U1','Current','2026-11-30');
                    INSERT INTO chat_logs VALUES('U1','Old','2026-10-01');
                ''')
            conn.close()
            calls = []

            class Client:
                def __init__(self, *args):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    pass

            def profile(*args):
                calls.append(args)
                return SimpleNamespace(display_name='New')

            errors = []
            ns = {'db': db, 'now_str': lambda: '2026-12-01 12:00:00',
                  'today': lambda: '2026-12-01', 'log_error': lambda *args: errors.append(args),
                  'ApiClient': Client, 'MessagingApi': lambda client: client, 'config': None,
                  'COUNT_SOURCE_ID': 'C1', 'check_line_member_profile': profile}
            ns['sync_visitor_blacklist'] = lambda: None
            exec(compile(ast.Module(body=functions, type_ignores=[]), 'visitors', 'exec'), ns)
            ns['init_visitor_db']()
            ns['init_visitor_db']()
            ns['refresh_visitor_names_daily']()
            ns['refresh_visitor_names_daily']()
            self.assertEqual(len(calls), 1)
            ns['track_visitor']('U1', '', 'C1', 'leave')
            ns['track_visitor']('U1', '', 'C1', 'join')
            with db() as conn:
                identity = conn.execute('SELECT * FROM visitor_identities').fetchone()
                self.assertEqual(identity['current_name'], 'New')
                self.assertEqual(identity['first_seen'], '2026-10-01')
                self.assertEqual(identity['id'], 1)
                events = conn.execute('SELECT kind,user_name FROM visitor_history').fetchall()
                self.assertEqual(sum(r['kind'] == 'rename' for r in events), 1)
                self.assertTrue({'Old', 'Current', 'New'} <= {r['user_name'] for r in events})
                self.assertTrue({'leave', 'join'} <= {r['kind'] for r in events})
            conn.close()
            self.assertFalse(errors)


if __name__ == '__main__':
    unittest.main()
