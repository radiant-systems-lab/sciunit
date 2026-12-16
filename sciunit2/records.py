
from sciunit2.exceptions import CommandError, MalformedExecutionId
from sciunit2 import timestamp

import os
import fcntl
import json
import re
import sqlite3

from contextlib import closing, contextmanager

LOCK_FILE = ".sciunit.lock"

# the executed command, time of execution and its size in bytes
class Metadata(object):
    __slots__ = '__d'

    def __init__(self, args):
        if isinstance(args, list):
            self.__d = {'cmd': args, 'started': str(timestamp.now())}
        else:
            self.__d = json.loads(args)

    def __str__(self):
        return json.dumps(self.__d, separators=(',', ':'))

    # cls is the class through which this method is invoked
    # s is the berkeleydb object for the project
    @classmethod
    def fromstring(cls, s):
        # cls is the construction function which constructs the
        # class object which calls it and then calls its __init__ function.
        # cls is a class factory. cls(s) is the same as calling Metadata(s)
        # or the constructor of the class which called this function.

        # returns the class object of type with which fromstring() is called.
        # It could be Metadata or any of its subclasses.
        return cls(s)

    @property
    def cmd(self):
        return self.__d['cmd']

    @property
    def started(self):
        return timestamp.fromstring(self.__d['started'])

    @property
    def size(self):
        return self.__d['size']

    @size.setter
    def size(self, val):
        self.__d['size'] = val


# encloses the sciunit database and handles all db operations
class ExecutionManager(object):
    __slots__ = ['__f', '__c', '__pending', '__fn']

    def __init__(self, location):
        self.__fn = os.path.join(location, 'sciunit.db')
        self.__f = sqlite3.connect(self.__fn, timeout=1)
        self.__c = self.__f.cursor()
        self.__c.execute("""CREATE TABLE IF NOT EXISTS revs (
                id integer primary key autoincrement not null,
                data text not null
            )""")

    def close(self):
        self.__f.close()

    @contextmanager
    def _locked(self, mode):
        # Coordinate on the persistent project even with different scratch disks.
        # Never lock the SQLite file itself or unlink the live lock inode.
        path = os.path.join(os.path.dirname(self.__fn), LOCK_FILE)
        with closing(self):
            fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            try:
                try:
                    fcntl.flock(fd, mode | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise CommandError('project busy, retry after the active operation') from exc
                yield self
            finally:
                os.close(fd)

    def exclusive(self):
        return self._locked(fcntl.LOCK_EX)

    def shared(self):
        return self._locked(fcntl.LOCK_SH)

    def add(self, args):
        # Reserve the SQLite writer before selecting the ID, including for
        # callers using the metadata API outside the CLI locking context.
        try:
            self.__c.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            if 'locked' in str(exc) or 'busy' in str(exc):
                raise CommandError('project busy, retry later') from exc
            raise
        next_id = self.get_last_id() + 1
        self.__pending = (next_id, Metadata(args))
        return self.__to_rev(next_id)

    def commit(self, size):
        k, v = self.__pending
        v.size = size
        self.__c.execute('INSERT INTO revs (id,data) VALUES (?,?)', (k, str(v)))
        self.__f.commit()
        return self.__to_rev(k), v

    def get_last_id(self):
        return self.__c.execute('SELECT COALESCE(MAX(id),0) FROM revs').fetchone()[0]

    def get(self, rev):
        # rev is the execution id in the format e<number>
        # looks up rev in the project database and
        # returns a new object of type Metadata.
        return Metadata.fromstring(self.__get(self.__to_id(rev)))

    def __get(self, i):
        script = "select * from revs where id = ?"

        row = self.__c.execute(script, [i]).fetchone()

        if row is not None:
            return row[1]
        else:
            raise CommandError('execution %r not found' % self.__to_rev(i))

    def last(self):
        rev = self.__to_rev(self.get_last_id())
        return rev, self.get(rev)

    def delete(self, rev):
        self.delete_id(self.__to_id(rev))

    def delete_id(self, id):
        self.__c.execute("DELETE FROM revs WHERE id = ?", (id,))
        self.__f.commit()

    def deletemany(self, revrange):
        start, end = self.__to_id_range(revrange)
        self.__c.execute("DELETE FROM revs WHERE id BETWEEN ? AND ?", (start, end))
        self.__f.commit()

    def sort(self, revls):
        raise CommandError("sorting executions is not implemented by this SQLite backend")

    @staticmethod
    def __to_rev(id_):
        return 'e%d' % id_

    @staticmethod
    def __to_id(rev):
        if not re.match(r'^e[1-9]\d*$', rev):
            raise MalformedExecutionId
        return int(rev[1:])

    @staticmethod
    def __to_id_range(revrange):
        r = re.match(r'^e([1-9]\d*)-([1-9]\d*)?$', revrange)
        if not r:
            raise MalformedExecutionId
        return tuple(int(x) if x is not None else x for x in r.groups())

    def list(self):
        for k, v in self.__c.execute("SELECT id, data FROM revs ORDER BY id"):
            yield self.__to_rev(k), Metadata.fromstring(v)
