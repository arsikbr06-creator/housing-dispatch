import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from tickets import ROOT

os.chdir(ROOT)


def tool(name):
    for folder in [os.getenv('JAVA_HOME'), *sorted((Path.home()/'.jdks').glob('*'), reverse=True)]:
        if folder:
            exe = Path(folder)/'bin'/(name + ('.exe' if os.name == 'nt' else ''))
            if exe.exists():
                return str(exe)
    return shutil.which(name) or name


def build():
    subprocess.run([tool('javac'), '-encoding', 'UTF-8', '--release', '17',
                    'Main.java', 'DispatchConsole.java'], check=True)


def call(lang, db, *args, fail=False):
    cmd = ([sys.executable, '-X', 'utf8', 'tickets.py'] if lang == 'Python' else
           [tool('java'), '--enable-native-access=ALL-UNNAMED', '-Dstdout.encoding=UTF-8',
            '-Dfile.encoding=UTF-8', '-cp', '.'+os.pathsep+'lib/*', 'DispatchConsole'])
    p = subprocess.run([*cmd, str(db), *args], capture_output=True, encoding='utf8', errors='replace')
    if (p.returncode != 0) != fail or fail and 'ERROR' not in p.stderr:
        raise RuntimeError((lang, args, p.stdout, p.stderr))
    return p.stdout.strip()


def demo():
    build()
    with TemporaryDirectory() as folder:
        db = Path(folder)/'demo.db'
        for line in [
            ['Python','init'],
            ['Python','add-at','NORMAL','Подъезд № 1','Нет освещения'],
            ['Java','add-at','EMERGENCY','Стояк № 2','Протечка'],
            ['Python','assign','worker-07'], ['Java','assign','worker-08'],
            ['Java','list','worker-07'],
            ['Java','move','2','ASSIGNED','IN_PROGRESS','worker-07'],
            ['Python','resolve','2','worker-07','Заменён клапан'],
            ['Java','move','2','RESOLVED','CLOSED','engineer'],
            ['Python','show','2'], ['Java','show','2'], ['Python','list']]:
            print('>', *line, flush=True)
            print(call(line[0], db, *line[1:]), flush=True)


if __name__ == '__main__':
    if 'test' in sys.argv:
        build()
        subprocess.run([sys.executable, 'tickets.py'], check=True)
        subprocess.run([tool('java'), 'Main'], check=True)
        for file in ['check_integration.py', 'check_boundaries.py']:
            subprocess.run([sys.executable, '-X', 'utf8', file], check=True)
    else:
        demo()
