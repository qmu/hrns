"""Durable evaluation-only admission ledger. No provider requests are sent here.

Prices are integer micro-USD per million tokens. Usage categories must be disjoint;
provider-specific normalization is required before this ledger can be used live.
"""
import json
from pathlib import Path
import sqlite3


class Refused(RuntimeError):
    pass


class Budget:
    def __init__(self, path, prices, campaign, per_run):
        for table in [prices, campaign, per_run]:
            if any(type(value) is not int or value < 0 for value in table.values()):
                raise ValueError('nonnegative integer prices and limits required')
        if set(prices) not in [{'input', 'cache_write', 'cached', 'output'},
                               {'input', 'cache_write', 'cache_write_12h', 'cached', 'output'},
                               {'input', 'cache_write_5m', 'cache_write_1h', 'cached', 'output'}]:
            raise ValueError('explicit input/cache/output prices required')
        if any(set(cap) != {'tokens', 'micro_usd', 'requests'} for cap in [campaign, per_run]):
            raise ValueError('three explicit caps required')
        self.prices, self.campaign, self.per_run = prices, campaign, per_run
        self.db = sqlite3.connect(Path(path), isolation_level=None, timeout=10)
        self.db.execute('CREATE TABLE IF NOT EXISTS config (value TEXT NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS halted (reason TEXT NOT NULL)')
        self.db.execute('''CREATE TABLE IF NOT EXISTS requests
            (id TEXT PRIMARY KEY, run TEXT NOT NULL, reserved_tokens INTEGER NOT NULL,
             reserved_usd INTEGER NOT NULL, actual_tokens INTEGER, actual_usd INTEGER, usage TEXT)''')
        config = json.dumps([prices, campaign, per_run], sort_keys=True)
        self.db.execute('BEGIN IMMEDIATE')
        try:
            prior = self.db.execute('SELECT value FROM config').fetchone()
            if prior is None:
                self.db.execute('INSERT INTO config VALUES (?)', [config])
            elif prior[0] != config:
                raise Refused('frozen prices or caps differ')
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK')
            self.db.close()
            raise

    def close(self):
        self.db.close()

    @staticmethod
    def integer(value):
        if type(value) is not int or value < 0:
            raise ValueError('expected nonnegative integer tokens')
        return value

    def cost(self, usage):
        return (sum(self.integer(usage[key]) * price for key, price in self.prices.items()) + 999999) // 1000000

    def totals(self, run=None):
        where, params = ('', []) if run is None else (' WHERE run=?', [run])
        row = self.db.execute('''SELECT COALESCE(SUM(COALESCE(actual_tokens,reserved_tokens)),0),
            COALESCE(SUM(COALESCE(actual_usd,reserved_usd)),0), COUNT(*) FROM requests''' + where, params).fetchone()
        return dict(zip(['tokens', 'micro_usd', 'requests'], row))

    def unresolved(self, run):
        return self.db.execute('SELECT id FROM requests WHERE run=? AND usage IS NULL', [run]).fetchall()

    def halt(self, reason):
        self.db.execute('INSERT INTO halted VALUES (?)', [reason])

    def can_reserve(self, run, max_input, max_output):
        """Read-only preflight; reserve() must still recheck atomically before dispatch."""
        max_input,max_output=self.integer(max_input),self.integer(max_output)
        added=dict(tokens=max_input+max_output,requests=1,
            micro_usd=(max_input*max(p for k,p in self.prices.items() if k!='output')
                       +max_output*self.prices['output']+999999)//1000000)
        if self.db.execute('SELECT reason FROM halted').fetchone():return False
        for scope,caps in [(None,self.campaign),(run,self.per_run)]:
            used=self.totals(scope)
            if any(used[k]+added[k]>caps[k] for k in caps):return False
        return True

    def reserve(self, request_id, run, max_input, max_output):
        # Worst input category covers cache-write prices as well as uncached input.
        tokens = self.integer(max_input) + self.integer(max_output)
        usd = (max_input * max(price for key, price in self.prices.items() if key != 'output')
               + max_output * self.prices['output'] + 999999) // 1000000
        self.db.execute('BEGIN IMMEDIATE')
        try:
            if self.db.execute('SELECT reason FROM halted').fetchone():
                raise Refused('campaign halted')
            for scope, caps in [(None, self.campaign), (run, self.per_run)]:
                used = self.totals(scope)
                added = dict(tokens=tokens, micro_usd=usd, requests=1)
                if any(used[k]+added[k] > caps[k] for k in caps):
                    raise Refused('budget exhausted')
            self.db.execute('INSERT INTO requests(id,run,reserved_tokens,reserved_usd) VALUES (?,?,?,?)',
                            [request_id, run, tokens, usd])
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK')
            raise

    def settle(self, request_id, usage):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            row = self.db.execute('SELECT reserved_tokens,reserved_usd,usage FROM requests WHERE id=?', [request_id]).fetchone()
            if row is None:
                raise Refused('unreserved request')
            if (not isinstance(usage, dict) or set(usage) != set(self.prices)
                    or any(type(v) is not int or v < 0 for v in usage.values())):
                self.db.execute('INSERT INTO halted VALUES (?)', ['missing normalized usage'])
                self.db.execute('COMMIT')
                raise Refused('missing usage; reservation retained and campaign halted')
            tokens = sum(self.integer(v) for v in usage.values())
            usd = self.cost(usage)
            encoded = json.dumps(usage, sort_keys=True)
            if row[2] is not None and row[2] != encoded:
                self.db.execute('INSERT INTO halted VALUES (?)', ['conflicting settlement'])
                self.db.execute('COMMIT')
                raise Refused('settlement conflict; campaign halted')
            self.db.execute('UPDATE requests SET actual_tokens=?,actual_usd=?,usage=? WHERE id=?',
                            [tokens, usd, encoded, request_id])
            overrun = tokens > row[0] or usd > row[1]
            if overrun:
                self.db.execute('INSERT INTO halted VALUES (?)', ['provider exceeded reservation'])
            self.db.execute('COMMIT')
            if overrun:
                raise Refused('actual overrun recorded; campaign halted')
        except BaseException:
            if self.db.in_transaction:
                self.db.execute('ROLLBACK')
            raise
