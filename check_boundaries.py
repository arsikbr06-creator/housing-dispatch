from contextlib import closing
from run import call, TemporaryDirectory, Path
from tickets import connect


def check(lang, path):
    def run(*args, fail=False):
        return call(lang, path, *args, fail=fail)

    def snapshot():
        return [db.execute('SELECT * FROM '+table+' ORDER BY id').fetchall()
                for table in ('ticket', 'ticket_event')]

    def reject(*args):
        before = snapshot()
        run(*args, fail=True)
        assert before == snapshot()
        print(lang, 'unchanged OK', *args)

    def rollback(status, *args):
        db.executescript(f"""CREATE TRIGGER stop_event BEFORE INSERT ON ticket_event
            WHEN NEW.status='{status}' BEGIN SELECT RAISE(ABORT,'test'); END;""")
        reject(*args)
        db.execute('DROP TRIGGER stop_event')
        run(*args)

    run('init')
    with closing(connect(path)) as db:
        reject('add', 'INVALID', 'test')
        reject('add', 'NORMAL', ' ')
        run('add-at', 'NORMAL', 'Room', 'Leak')
        reject('assign', ' ')
        reject('show', '99')
        rollback('ASSIGNED', 'assign', 'worker')
        reject('move', '1', 'ASSIGNED', 'CLOSED', 'engineer')
        reject('resolve', '1', 'worker', 'Repair')
        run('move', '1', 'ASSIGNED', 'IN_PROGRESS', 'worker')
        reject('move', '1', 'ASSIGNED', 'IN_PROGRESS', 'worker')
        reject('resolve', '1', 'worker', ' ')
        rollback('RESOLVED', 'resolve', '1', 'worker', 'Repair')
        assert 'RESULT Repair' in run('show', '1')


if __name__ == '__main__':
    for language in ('Python', 'Java'):
        with TemporaryDirectory() as folder:
            check(language, Path(folder)/'test.db')
