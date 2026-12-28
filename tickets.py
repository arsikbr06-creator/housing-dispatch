"""Диспетчеризация заявок одного дома."""
import sqlite3
import sys
from collections import deque
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NEXT = dict(ASSIGNED='IN_PROGRESS', IN_PROGRESS='RESOLVED', RESOLVED='CLOSED')


def connect(path):
    db = sqlite3.connect(path)
    db.execute('PRAGMA foreign_keys=ON')
    return db


def script(db, name):
    db.executescript((ROOT / name).read_text(encoding='utf8'))


def log(db, number, status, actor):
    if not actor.strip():
        raise ValueError('Empty actor')
    db.execute('INSERT INTO ticket_event(ticket_id,status,actor) VALUES(?,?,?)',
               (number, status, actor))


def register(db, urgency, description, location=None, building=1, unit=None):
    if not description.strip() or location is not None and not location.strip():
        raise ValueError('Empty description or location')
    with db:
        number = db.execute("""INSERT INTO ticket
            (building_id,unit_id,urgency,description,location) VALUES(?,?,?,?,?)""",
                            (building, unit, urgency, description, location)).lastrowid
        log(db, number, 'NEW', 'dispatcher')
    return number


def restore_queues(db, building=1):
    queues = deque(), deque()
    for number, urgency in db.execute(
            "SELECT id,urgency FROM ticket WHERE building_id=? AND status='NEW' ORDER BY id",
            (building,)):
        queues[urgency == 'NORMAL'].append(number)
    return queues


def assign_next(db, worker, queues=None):
    if not worker.strip():
        raise ValueError('Empty assignee')
    if queues is not None:
        queue = queues[0] or queues[1]
        if not queue:
            return None
    with db:
        if queues is None:
            rows = db.execute("""UPDATE ticket SET status='ASSIGNED', assignee=?
                WHERE id=(SELECT id FROM ticket WHERE building_id=1 AND status='NEW'
                ORDER BY (urgency='EMERGENCY') DESC, id LIMIT 1) RETURNING id""",
                              (worker,)).fetchall()
            if not rows:
                return None
            number = rows[0][0]
        else:
            number = queue[0]
            if not db.execute("""UPDATE ticket SET status='ASSIGNED',assignee=?
                              WHERE id=? AND status='NEW'""", (worker, number)).rowcount:
                raise ValueError('Stale queue')
        log(db, number, 'ASSIGNED', 'dispatcher')
    if queues is not None:
        queue.popleft()
    return number


def transition(db, number, old, new, actor, result=None):
    if NEXT.get(old) != new or result is not None and not result.strip():
        raise ValueError('Invalid transition or result')
    with db:
        if not db.execute("""UPDATE ticket SET status=?,repair_result=coalesce(?,repair_result)
                          WHERE id=? AND status=? AND building_id=1""",
                          (new, result, number, old)).rowcount:
            raise ValueError('Unknown ticket or stale status')
        log(db, number, new, actor)


def command(db, args):
    match args:
        case ['init']:
            script(db, 'schema.sql')
            print('READY')
        case ['add', priority, text]:
            print('NEW', register(db, priority, text))
        case ['add-at', priority, place, text]:
            print('NEW', register(db, priority, text, place))
        case ['assign', worker]:
            n = assign_next(db, worker)
            print(f'ASSIGNED {n} {worker}' if n else 'EMPTY')
        case ['move', n, old, new, actor]:
            transition(db, n, old, new, actor)
            print(new, n)
        case ['resolve', n, actor, result]:
            transition(db, n, 'IN_PROGRESS', 'RESOLVED', actor, result)
            print('RESOLVED', n)
        case ['show', n]:
            row = db.execute("""SELECT id,status,coalesce(assignee,'-'),description,
                             location,repair_result FROM ticket WHERE id=? AND building_id=1""",
                             (n,)).fetchone()
            if not row:
                raise ValueError('Unknown ticket')
            print('TICKET', *row[:4])
            for label, value in zip(('PLACE', 'RESULT'), row[4:]):
                if value:
                    print(label, value)
            for event in db.execute('SELECT status,actor FROM ticket_event WHERE ticket_id=? ORDER BY id', (n,)):
                print('EVENT', *event)
        case ['list'] | ['list', _]:
            rows = db.execute("""SELECT id,status,urgency,coalesce(assignee,'-'),'|',
                              coalesce(location,'-'),'|',description FROM ticket
                              WHERE building_id=1 AND status<>'CLOSED'
                              AND (? IS NULL OR assignee=?) ORDER BY id""",
                              (args[1] if len(args) == 2 else None,) * 2).fetchall()
            for row in rows:
                print('OPEN', *row)
            print('TOTAL', len(rows))
        case _:
            raise ValueError('See README.md')


def self_test():
    with closing(connect(':memory:')) as db:
        script(db, 'schema.sql')
        script(db, 'seed.sql')
        queues = restore_queues(db)
        assert [assign_next(db, 'worker', queues) for _ in range(4)] == [2, 3, 1, None]
        try:
            register(db, 'NORMAL', 'Test', unit=2)
        except sqlite3.IntegrityError:
            print('Python FIFO + foreign key OK')
        else:
            raise AssertionError('Foreign key')


if __name__ == '__main__':
    if len(sys.argv) == 1:
        self_test()
    else:
        try:
            with closing(connect(sys.argv[1])) as connection:
                command(connection, sys.argv[2:])
        except (sqlite3.Error, ValueError) as error:
            sys.exit(f'ERROR {error}')
