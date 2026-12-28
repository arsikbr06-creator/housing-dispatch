from contextlib import closing
from run import call, TemporaryDirectory, Path
from tickets import connect


def check(first, second, path):
    call(first, path, 'init')
    call(first, path, 'add-at', 'NORMAL', 'Entrance 1', 'Light out')
    call(second, path, 'add-at', 'EMERGENCY', 'Riser 2', 'Leak')
    call(first, path, 'add', 'EMERGENCY', 'Smoke')
    for lang, number, worker in [(first, 2, 'worker-07'), (second, 3, 'worker-09'),
                                 (first, 1, 'worker-08')]:
        assert call(lang, path, 'assign', worker) == f'ASSIGNED {number} {worker}'
    assert call(second, path, 'assign', 'other') == 'EMPTY'
    assert call(first, path, 'list', 'worker-07').endswith('TOTAL 1')
    call(second, path, 'move', '2', 'ASSIGNED', 'IN_PROGRESS', 'worker-07')
    call(first, path, 'resolve', '2', 'worker-07', 'Replaced valve')
    call(second, path, 'move', '2', 'RESOLVED', 'CLOSED', 'engineer')
    card = call(first, path, 'show', '2')
    assert card == call(second, path, 'show', '2')
    assert card.splitlines() == [
        'TICKET 2 CLOSED worker-07 Leak', 'PLACE Riser 2', 'RESULT Replaced valve',
        'EVENT NEW dispatcher', 'EVENT ASSIGNED dispatcher', 'EVENT IN_PROGRESS worker-07',
        'EVENT RESOLVED worker-07', 'EVENT CLOSED engineer']
    assert call(first, path, 'list') == call(second, path, 'list')
    with closing(connect(path)) as db:
        assert db.execute('SELECT count(*) FROM ticket').fetchone() == (3,)
        assert db.execute('SELECT count(*) FROM ticket_event').fetchone() == (9,)
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
    print(first, '->', second, 'OK | 2 3 1 | 3 tickets | 9 events')
    print(card)


if __name__ == '__main__':
    with TemporaryDirectory() as folder:
        check('Python', 'Java', Path(folder)/'a.db')
        check('Java', 'Python', Path(folder)/'b.db')
