"""SQLite账户仓储：加盐PBKDF2密码校验、事务战绩与录像关联。"""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import hmac
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import unicodedata
import uuid
from .model import GameError


@dataclass(frozen=True)
class UserProfile:
    id: str
    username: str
    games: int
    wins: int


def username_key(value):
    if not isinstance(value,str):
        raise GameError("用户名格式不合法")
    value = unicodedata.normalize("NFKC",value).strip()
    if not re.fullmatch(r"[\w-]{2,24}",value):
        raise GameError("用户名需为2至24位字母、数字、汉字、下划线或短横线")
    return value,value.casefold()


class AccountRepository:
    iterations = 600000

    def __init__(self,path,iterations=None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.rounds = iterations or self.iterations
        self.lock = threading.RLock()
        self.connection = sqlite3.connect(str(self.path),timeout=10,check_same_thread=False,isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.executescript('''
        CREATE TABLE IF NOT EXISTS users(
          id TEXT PRIMARY KEY, username TEXT NOT NULL, canonical TEXT UNIQUE NOT NULL,
          salt BLOB NOT NULL, verifier BLOB NOT NULL, iterations INTEGER NOT NULL,
          games INTEGER NOT NULL DEFAULT 0 CHECK(games>=0),
          wins INTEGER NOT NULL DEFAULT 0 CHECK(wins>=0 AND wins<=games));
        CREATE TABLE IF NOT EXISTS results(
          match_id TEXT PRIMARY KEY, kind TEXT NOT NULL, winner INTEGER NOT NULL,
          black_id TEXT, white_id TEXT);
        CREATE TABLE IF NOT EXISTS recordings(
          recording_id TEXT NOT NULL, user_id TEXT NOT NULL REFERENCES users(id),
          file_path TEXT NOT NULL, PRIMARY KEY(recording_id,user_id));
        ''')

    @contextmanager
    def transaction(self):
        with self.lock:
            try:
                self.connection.execute("BEGIN IMMEDIATE")
                yield self.connection
                self.connection.commit()
            except sqlite3.Error as exc:
                self.connection.rollback()
                raise GameError("账户文件读写失败，操作未记入战绩") from exc
            except Exception:
                self.connection.rollback()
                raise

    @staticmethod
    def profile(row):
        return UserProfile(row["id"],row["username"],row["games"],row["wins"])

    def register(self,username,password):
        display,canonical = username_key(username)
        if not isinstance(password,str) or not 8 <= len(password) <= 128:
            raise GameError("密码长度需为8至128位")
        salt = secrets.token_bytes(16)
        verifier = hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),salt,self.rounds)
        user_id = uuid.uuid4().hex
        with self.transaction() as db:
            if db.execute("SELECT 1 FROM users WHERE canonical=?",(canonical,)).fetchone():
                raise GameError("用户名已注册")
            db.execute("INSERT INTO users(id,username,canonical,salt,verifier,iterations) VALUES(?,?,?,?,?,?)",
                       (user_id,display,canonical,salt,verifier,self.rounds))
        return self.get(user_id)

    def authenticate(self,username,password):
        _,canonical = username_key(username)
        if not isinstance(password,str) or len(password) > 128:
            raise GameError("用户名或密码错误")
        with self.lock:
            row = self.connection.execute("SELECT * FROM users WHERE canonical=?",(canonical,)).fetchone()
        if row is None:
            raise GameError("用户名或密码错误")
        candidate = hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),row["salt"],row["iterations"])
        if not hmac.compare_digest(candidate,row["verifier"]):
            raise GameError("用户名或密码错误")
        return self.profile(row)

    def challenge(self,username):
        _,canonical = username_key(username)
        with self.lock:
            row = self.connection.execute("SELECT salt,iterations FROM users WHERE canonical=?",(canonical,)).fetchone()
        if row is None:
            raise GameError("用户名或密码错误")
        return {"salt":bytes(row["salt"]).hex(),"iterations":row["iterations"],"canonical":canonical}

    def verify_proof(self,username,message,proof):
        _,canonical = username_key(username)
        with self.lock:
            row = self.connection.execute("SELECT * FROM users WHERE canonical=?",(canonical,)).fetchone()
        if row is None or not isinstance(proof,str):
            raise GameError("用户名或密码错误")
        expected = hmac.new(row["verifier"],message.encode("utf-8"),"sha256").hexdigest()
        if not hmac.compare_digest(expected,proof):
            raise GameError("用户名或密码错误")
        return self.profile(row)

    def get(self,user_id):
        with self.lock:
            row = self.connection.execute("SELECT * FROM users WHERE id=?",(user_id,)).fetchone()
        if row is None:
            raise GameError("账号不存在")
        return self.profile(row)

    def record_result(self,match_id,kind,winner,account_ids):
        assert len(account_ids) == 2
        if account_ids[0] is not None and account_ids[0] == account_ids[1]:
            raise GameError("同一账号不能同时占据双方")
        with self.transaction() as db:
            result = db.execute("INSERT OR IGNORE INTO results VALUES(?,?,?,?,?)",(match_id,kind,int(winner),*account_ids))
            if not result.rowcount:
                return False
            for color,user_id in enumerate(account_ids,1):
                if user_id:
                    db.execute("UPDATE users SET games=games+1,wins=wins+? WHERE id=?",(int(winner==color),user_id))
        return True

    def revoke_result(self,match_id):
        with self.transaction() as db:
            row = db.execute("SELECT * FROM results WHERE match_id=?",(match_id,)).fetchone()
            if row is None:
                return False
            for color,name in [(1,"black_id"),(2,"white_id")]:
                if row[name]:
                    db.execute("UPDATE users SET games=games-1,wins=wins-? WHERE id=?",(int(row["winner"]==color),row[name]))
            db.execute("DELETE FROM results WHERE match_id=?",(match_id,))
        return True

    def attach_recording(self,recording_id,account_ids,path):
        location = str(path)
        if not location.startswith("client-download://"):
            location = str(Path(path).resolve())
        with self.transaction() as db:
            for user_id in set(account_ids)-{None}:
                db.execute("INSERT OR REPLACE INTO recordings VALUES(?,?,?)",(recording_id,user_id,location))

    def recordings(self,user_id):
        with self.lock:
            rows = self.connection.execute("SELECT recording_id,file_path FROM recordings WHERE user_id=? ORDER BY rowid",(user_id,)).fetchall()
        return [dict(row) for row in rows]

    def close(self):
        with self.lock:
            self.connection.close()
