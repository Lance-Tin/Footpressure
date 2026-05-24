import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ui import App


def main():
    app = App()
    app.protocol('WM_DELETE_WINDOW', app.on_close)
    app.mainloop()


if __name__ == '__main__':
    main()
