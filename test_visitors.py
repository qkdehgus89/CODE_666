import ast
import pathlib
import re
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace
from datetime import datetime, timedelta


class VisitorTests(unittest.TestCase):
    def test_personal_week_counts_include_zero_days(self):
        tree = ast.parse(pathlib.Path(__file__).with_name('main.py').read_text(encoding='utf-8'))
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'my_weekly_madi_text')

        class Connection(sqlite3.Connection):
            def close(self):
                pass

        conn = sqlite3.connect(':memory:', factory=Connection)
        conn.row_factory = sqlite3.Row
        conn.executescript('''
            CREATE TABLE counts(user_id TEXT,source_id TEXT,date TEXT,count INTEGER);
            INSERT INTO counts VALUES('A','C1','2026-11-26',10),('A','C1','2026-12-02',20),
            ('A','C1','2026-11-25',999),('B','C1','2026-12-02',999),('A','C2','2026-12-02',999);
        ''')
        ns = {'db': lambda: conn, 'COUNT_SOURCE_ID': 'C1', 'datetime': datetime, 'timedelta': timedelta}
        exec(compile(ast.Module(body=[function], type_ignores=[]), 'madi', 'exec'), ns)
        result = ns['my_weekly_madi_text']('A', '2026-12-02')
        self.assertIn('총 30마디', result)
        self.assertIn('11-27 · 0마디', result)
        self.assertIn('12-02 · 20마디', result)
        self.assertNotIn('999', result)
        sqlite3.Connection.close(conn)

    def test_received_mentions_filter_room_self_and_inactive(self):
        tree = ast.parse(pathlib.Path(__file__).with_name('main.py').read_text(encoding='utf-8'))
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'my_mentions_text')

        class Connection(sqlite3.Connection):
            def close(self):
                pass

        conn = sqlite3.connect(':memory:', factory=Connection)
        conn.row_factory = sqlite3.Row
        conn.executescript('''
            CREATE TABLE users(user_id TEXT,user_name TEXT,is_active INTEGER);
            CREATE TABLE deleted_users(original_user_id TEXT);
            CREATE TABLE mention_logs(target_user_id TEXT,sender_user_id TEXT,source_id TEXT,date TEXT);
            INSERT INTO users VALUES('A','Me',1),('B','Friend',1),('C','Inactive',0),('D','Deleted',1);
            INSERT INTO deleted_users VALUES('D');
            INSERT INTO mention_logs VALUES('A','B','C1','2026-12-02'),('A','B','C1','2026-12-01'),
            ('A','A','C1','2026-12-02'),('A','C','C1','2026-12-02'),('A','D','C1','2026-12-02'),
            ('A','B','C2','2026-12-02');
            INSERT INTO mention_logs VALUES('B','A','C1','2026-12-02'),('B','A','C1','2026-12-02'),
            ('B','A','C1','2026-12-01'),('C','A','C1','2026-12-02'),('D','A','C1','2026-12-02');
        ''')
        ns = {'db': lambda: conn, 'COUNT_SOURCE_ID': 'C1', 'display_nickname': lambda value: value}
        exec(compile(ast.Module(body=[function], type_ignores=[]), 'mentions', 'exec'), ns)
        result = ns['my_mentions_text']('A', '2026-12-02', 'DM')
        self.assertIn('오늘: 1회', result)
        self.assertIn('누적: 2회', result)
        self.assertIn('Friend', result)
        self.assertNotIn('Inactive', result)
        self.assertNotIn('Deleted', result)
        sent = result.split('💬 내가 언급한 기록')[1]
        self.assertIn('오늘: 2회', sent)
        self.assertIn('누적: 3회', sent)
        self.assertIn('Friend', sent)
        sqlite3.Connection.close(conn)

    def test_win_rates_count_only_completed_games(self):
        tree = ast.parse(pathlib.Path(__file__).with_name('main.py').read_text(encoding='utf-8'))
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'duel_win_rate_text')

        class Connection(sqlite3.Connection):
            def close(self):
                pass

        conn = sqlite3.connect(':memory:', factory=Connection)
        conn.row_factory = sqlite3.Row
        conn.executescript('''
            CREATE TABLE dice_duels(challenger_user_id TEXT,target_user_id TEXT,challenger_roll INTEGER,target_roll INTEGER,duel_type TEXT,status TEXT);
            CREATE TABLE coin_duels(challenger_user_id TEXT,target_user_id TEXT,challenger_side TEXT,target_side TEXT,result_side TEXT,status TEXT);
            INSERT INTO dice_duels VALUES('U1','U2',90,10,'high','completed');
            INSERT INTO dice_duels VALUES('U2','U1',10,90,'low','completed');
            INSERT INTO dice_duels VALUES('U1','U2',90,10,'high','cancelled');
            INSERT INTO coin_duels VALUES('U2','U1','앞면','뒷면','뒷면','completed');
        ''')
        ns = {'db': lambda: conn, 'resolve_active_user_by_nickname': lambda *a, **k: ({'user_id':'U1','user_name':'Test'},None),
              'display_nickname': lambda value: value}
        exec(compile(ast.Module(body=[function], type_ignores=[]), 'rates', 'exec'), ns)
        result = ns['duel_win_rate_text']('Test')
        self.assertIn('3전 2승 1패', result)
        self.assertIn('66.7%', result)
        sqlite3.Connection.close(conn)

    def test_regions_use_roster_and_deduplicate(self):
        tree = ast.parse(pathlib.Path(__file__).with_name('main.py').read_text(encoding='utf-8'))
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in {'region_members_text', 'region_city_name'}]
        first = {'user_id': 'U1', 'name': 'One', 'birth': '99', 'region': '-'}
        second = {'user_id': 'U2', 'name': 'Two', 'birth': '98', 'region': '경기광주'}
        ns = {'re': re, 'code666_member_list_text': lambda **kwargs: {'male': [first, first], 'female': [second]},
              'get_genealogy_content': lambda: '',
              'parse_manual_genealogy_profiles': lambda content: [{'name': 'One', 'age': '99', 'region': '경광'}],
              'clean_keyword': lambda value: value,
              'normalize_code666_birth_year': lambda value: value,
              'code666_is_blank_region': lambda value: value in ('', '-', None),
              'code666_member_display_parts': lambda r: (r['name'], r['birth'], r['region']),
              'row_value': lambda r, key: r.get(key), 'code666_birth_sort_key': lambda r: r['birth']}
        exec(compile(ast.Module(body=functions, type_ignores=[]), 'region', 'exec'), ns)
        city = ns['region_city_name']
        self.assertEqual(city('금천구'), '서울')
        self.assertEqual(city('광진'), '서울')
        self.assertEqual(city('수원시 영통구'), '수원')
        self.assertEqual(city('경기도 성남시 분당구'), '성남')
        self.assertEqual(city('광주'), '전광(전라도광주)')
        self.assertEqual(city('경기광주'), '경기광주')
        self.assertEqual(city('철원💉'), '철원')
        result = ns['region_members_text']()
        self.assertEqual(result.count('One'), 1)
        self.assertEqual(result.count('Two'), 1)
        self.assertIn('2명', result)
        self.assertIn('경기광주', result)
        self.assertNotIn('One', ns['region_members_text']('전주'))

    def test_blacklist_compaction_keeps_links(self):
        tree = ast.parse(pathlib.Path(__file__).with_name('main.py').read_text(encoding='utf-8'))
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'compact_blacklist_numbers')

        class Connection(sqlite3.Connection):
            def close(self):
                pass

        conn = sqlite3.connect(':memory:', factory=Connection)
        conn.row_factory = sqlite3.Row
        conn.executescript('''
            CREATE TABLE system_flags(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE blacklist_entries(id INTEGER PRIMARY KEY AUTOINCREMENT,nickname TEXT,is_active INTEGER);
            CREATE TABLE blacklist_visitor_links(blacklist_id INTEGER PRIMARY KEY,user_id TEXT);
            CREATE TABLE blacklist_visitor_aliases(blacklist_id INTEGER,normalized_name TEXT,PRIMARY KEY(blacklist_id,normalized_name));
            INSERT INTO blacklist_entries VALUES(2,'Deleted',0),(4,'First',1),(9,'Second',1);
            INSERT INTO blacklist_visitor_links VALUES(9,'U9');
            INSERT INTO blacklist_visitor_aliases VALUES(9,'Alias');
        ''')
        ns = {'db': lambda: conn, 'now_str': lambda: '2026-12-01'}
        exec(compile(ast.Module(body=[function], type_ignores=[]), 'compact', 'exec'), ns)
        ns['compact_blacklist_numbers']()
        ns['compact_blacklist_numbers']()
        self.assertEqual([tuple(r) for r in conn.execute('SELECT id,nickname FROM blacklist_entries WHERE is_active=1 ORDER BY id')],
                         [(1, 'First'), (2, 'Second')])
        self.assertEqual(conn.execute('SELECT blacklist_id FROM blacklist_visitor_links').fetchone()[0], 2)
        self.assertEqual(conn.execute('SELECT blacklist_id FROM blacklist_visitor_aliases').fetchone()[0], 2)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM blacklist_entries').fetchone()[0], 3)
        sqlite3.Connection.close(conn)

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
