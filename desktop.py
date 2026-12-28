import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
from tickets import ROOT, connect, script, register, assign_next, transition, NEXT

names = dict(NEW='Новая', ASSIGNED='Назначена', IN_PROGRESS='В работе',
             RESOLVED='Выполнена', CLOSED='Закрыта')
actions = dict(ASSIGNED='Начать работу', IN_PROGRESS='Записать результат',
               RESOLVED='Закрыть заявку')
navy, teal, bg = '#162D43', '#006F68', '#EFF4F7'
root = tk.Tk()
root.title('Диспетчерская   /   Садовая, 12')
root.configure(bg=bg)
root.geometry('1060x650')
root.minsize(890, 560)
root.option_add('*Font', ('Segoe UI', 11))
db = connect(ROOT / 'desk.db')
if not db.execute("SELECT 1 FROM sqlite_master WHERE name='ticket'").fetchone():
    script(db, 'schema.sql')
    script(db, 'seed.sql')


def bar(parent, color, **options):
    frame = tk.Frame(parent, bg=color)
    frame.pack(fill='x', **options)
    return frame


def label(parent, text='', size=11, color=navy, weight='normal', **opts):
    item = tk.Label(parent, text=text, fg=color, bg=parent['bg'],
                    font=('Segoe UI', size, weight), justify='left', anchor='w')
    item.pack(**opts)
    return item


def button(parent, text, cmd, color=teal, side='left'):
    b = tk.Button(parent, text=text, command=cmd, fg='white', bg=color,
                  relief='flat', cursor='hand2', padx=13, pady=6)
    b.pack(side=side, padx=4)
    return b


def ask(title, hint, value=''):
    answer = simpledialog.askstring(title, hint, initialvalue=value, parent=root)
    return answer.strip() if answer else ''


def add():
    text = ask('Новая заявка', 'Что произошло?')
    if not text:
        return
    place = ask('Место', 'Где находится неисправность?')
    if place:
        priority = 'EMERGENCY' if messagebox.askyesno('Приоритет', 'Аварийная заявка?') else 'NORMAL'
        refresh(register(db, priority, text, place))


def assign():
    worker = ask('Назначение по очереди', 'Исполнитель', 'worker-07')
    if worker:
        n = assign_next(db, worker)
        if n is None:
            messagebox.showinfo('Очередь', 'Новых заявок нет')
        else:
            refresh(n)


def advance():
    n = tree.focus()
    status, worker = db.execute('SELECT status,assignee FROM ticket WHERE id=?', (n,)).fetchone()
    result = None
    if status == 'IN_PROGRESS':
        result = ask('Выполненная работа', 'Что сделано?')
        if not result:
            return
    actor = 'engineer' if status == 'RESOLVED' else worker
    transition(db, n, status, NEXT[status], actor, result)
    refresh(int(n))


def card(*_):
    n = tree.focus()
    if not n:
        return
    title, place, status, result = db.execute(
        'SELECT description, location, status, repair_result FROM ticket WHERE id=?', (n,)).fetchone()
    detail.config(text=f'№ {n}   {title}   /   {place}', wraplength=825)
    note.config(text='Результат работы  ·  '+(result or 'пока не указан'), wraplength=820)
    events = db.execute('SELECT status,actor FROM ticket_event WHERE ticket_id=? ORDER BY id', (n,))
    history.config(text='     →     '.join(names[s]+'\n'+a for s,a in events).replace('\n',' · '),
                   wraplength=840)
    step.config(text=actions.get(status, 'Ожидает назначения' if status=='NEW' else 'Закрыта'),
                state='normal' if status in actions else 'disabled')


def refresh(select=0):
    tree.delete(*tree.get_children())
    rows = db.execute("""SELECT id,description,location,urgency,status,assignee FROM ticket
                         WHERE building_id=1 ORDER BY id""").fetchall()
    for n, text, place, urgency, status, worker in rows:
        urgent = urgency == 'EMERGENCY'
        tag = 'done' if status == 'CLOSED' else 'urgent' if urgent else 'normal'
        tree.insert('', 'end', iid=str(n), tags=(tag,), values=(
            n,text,place,'Аварийный' if urgent else 'Обычный',names[status],worker or '—'))
    count.config(text=f'Заявок всего  {len(rows)}      Открыто  {sum(r[4]!="CLOSED" for r in rows)}')
    n = str(select or rows[0][0])
    tree.focus(n)
    tree.selection_set(n)
    tree.see(n)
    card()


def repeat():
    if messagebox.askyesno('Новый показ', 'Сохранить текущую базу в резервной копии и начать заново?'):
        from uuid import uuid4
        backup = connect(ROOT / f'backup-{uuid4().hex[:8]}.db')
        db.backup(backup)
        backup.close()
        db.executescript('BEGIN; DELETE FROM ticket_event; DELETE FROM ticket; COMMIT;')
        script(db, 'seed.sql')
        refresh()


head = bar(root, navy)
label(head, 'Диспетчерская', 20, 'white', 'bold', side='left', padx=24, pady=15)
label(head, 'ул. Садовая, 12     /     Учебная база', 11, '#B5D9DD', side='right', padx=24)
tools = bar(root, bg, padx=18, pady=16)
button(tools, '+  Новая заявка', add, navy)
button(tools, 'Назначить следующую', assign)
button(tools, 'Новый показ', repeat, '#52687C', 'right')
count = label(tools, side='right', padx=10)
style = ttk.Style()
style.theme_use('clam')
style.configure('Treeview', rowheight=39, font=('Segoe UI',11), borderwidth=0)
style.configure('Treeview.Heading', background='#DDE8ED', foreground=navy,
                font=('Segoe UI',10,'bold'), padding=7)
style.map('Treeview', background=[('selected',teal)], foreground=[('selected','white')])
cols = ['№','Обращение','Место','Приоритет','Статус','Исполнитель']
tree = ttk.Treeview(root, columns=cols, show='headings', selectmode='browse', height=5)
for c,w in zip(cols,[45,215,164,125,122,118]):
    tree.heading(c,text=c,anchor='w')
    tree.column(c,width=w,minwidth=38)
tree.tag_configure('urgent', foreground='#A53620', background='#FFF3EC')
tree.tag_configure('done', foreground='#61727D', background='#F4F7F9')
tree.pack(fill='both', expand=True, padx=22)
tree.bind('<<TreeviewSelect>>',card)
panel = bar(root, 'white', padx=22, pady=16)
detail = label(panel, size=14, weight='bold', fill='x', padx=16, pady=8)
note = label(panel, fill='x', padx=16)
history = label(panel, color=teal, fill='x', padx=16, pady=10)
footer = bar(panel,'white',padx=12,pady=10)
step = button(footer, '', advance)
label(footer, 'Назначение учитывает приоритет, затем номер заявки.', 10,
      '#53687B', side='left', padx=12)
refresh()
if __name__ == '__main__':
    root.mainloop()
    db.close()
