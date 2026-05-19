from PySide6.QtCore import QCoreApplication
import os, sys
# Ensure project root is on sys.path so `import main` works when running from tests dir
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import main

app = QCoreApplication([])
worker = main.ADBCommandWorker(os.getcwd(), ['adb', 'start-server'], 'Iniciar ADB')

def on_finished(ok, desc, out):
    print('WORKER_FINISHED', ok, desc, out[:300])
    app.exit(0 if ok else 2)

worker.finished_signal.connect(on_finished)
worker.start()
ret = app.exec()
print('APP_EXIT', ret)
