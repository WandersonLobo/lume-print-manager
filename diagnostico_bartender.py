
import sys

from pywinauto import Desktop, Application

sys.stdout.reconfigure(encoding="utf-8")

desktop = Desktop(backend="win32")

janelas = [
    janela
    for janela in desktop.windows()
    if janela.class_name() == "BartendWindowClass"
]

if len(janelas) != 1:
    raise RuntimeError(
        "Mantenha apenas uma janela principal do BarTender aberta."
    )

pid = janelas[0].process_id()

print(f"PID do BarTender: {pid}")

for backend in ("win32", "uia"):
    print("\n" + "=" * 60)
    print(f"BACKEND: {backend}")
    print("=" * 60)

    app = Application(backend=backend).connect(process=pid)

    for janela in app.windows():
        print("\n" + "-" * 60)
        print(f"Janela: {janela.window_text()}")
        print(f"Classe: {janela.class_name()}")
        print(f"Handle: {janela.handle}")
        print("-" * 60)

        try:
            app.window(
                handle=janela.handle
            ).print_control_identifiers()

        except Exception as erro:
            print(f"Erro na inspeção: {erro}")
