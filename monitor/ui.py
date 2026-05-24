import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import csv
import datetime
from collections import deque

import matplotlib
matplotlib.use('TkAgg')
matplotlib.rcParams['font.family'] = ['Microsoft YaHei', 'SimHei', 'sans-serif']
matplotlib.rcParams['axes.unicode_minus'] = False

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from serial_reader import SerialReader

MAX_POINTS = 100
MAX_PRESSURE = 5000.0   # display range upper bound (g)

# ── colour palette ──────────────────────────────────────────────────────────
CLR_ACTIVE   = '#43A047'   # green  – "有压力"
CLR_IDLE     = '#BDBDBD'   # grey   – "无压力"
CLR_BLUE     = '#1565C0'   # accent blue for pressure number
CLR_LINE     = '#1976D2'   # chart line
CLR_BAR_BG   = '#EEEEEE'   # top bar background


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('足底压力监控系统')
        self.geometry('1060x660')
        self.minsize(820, 520)

        self._reader: SerialReader | None = None
        self._pressures: deque = deque(maxlen=MAX_POINTS)
        self._all_records: list = []   # [(ts_str, pressure), ...]
        self._chart_dirty = False

        self._build_top_bar()
        self._build_main()
        self._refresh_ports()
        self._poll()

    # ── layout builders ─────────────────────────────────────────────────────

    def _build_top_bar(self):
        bar = tk.Frame(self, bg=CLR_BAR_BG, pady=7, padx=12, relief=tk.GROOVE, bd=1)
        bar.pack(fill=tk.X)

        tk.Label(bar, text='串口:', bg=CLR_BAR_BG, font=('Arial', 10)).pack(side=tk.LEFT)

        self._port_var = tk.StringVar()
        self._port_cb = ttk.Combobox(
            bar, textvariable=self._port_var, width=13, state='readonly', font=('Arial', 10)
        )
        self._port_cb.pack(side=tk.LEFT, padx=(4, 2))

        ttk.Button(bar, text='刷新', command=self._refresh_ports, width=5).pack(side=tk.LEFT, padx=2)

        self._conn_btn = ttk.Button(bar, text='连接', command=self._toggle_connect, width=8)
        self._conn_btn.pack(side=tk.LEFT, padx=10)

        self._conn_lbl = tk.Label(
            bar, text='● 未连接', fg='#9E9E9E', bg=CLR_BAR_BG, font=('Arial', 10)
        )
        self._conn_lbl.pack(side=tk.LEFT, padx=2)

    def _build_main(self):
        container = tk.Frame(self)
        container.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)

        self._build_left_panel(container)
        self._build_chart(container)

    def _build_left_panel(self, parent):
        left = tk.Frame(parent, width=240, bd=1, relief=tk.GROOVE)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 6))
        left.pack_propagate(False)

        # ── current pressure ──────────────────────────────────────────────
        tk.Label(left, text='当前压力', font=('Arial', 11, 'bold')).pack(pady=(16, 0))
        self._pres_lbl = tk.Label(
            left, text='---', font=('Arial', 54, 'bold'), fg=CLR_BLUE
        )
        self._pres_lbl.pack(pady=(0, 0))
        tk.Label(left, text='克  (g)', font=('Arial', 11), fg='#555').pack()

        ttk.Separator(left, orient='horizontal').pack(fill=tk.X, padx=18, pady=10)

        # ── status LED + text ─────────────────────────────────────────────
        row = tk.Frame(left)
        row.pack()
        self._led = tk.Canvas(row, width=26, height=26, highlightthickness=0, bg=self.cget('bg'))
        self._led.pack(side=tk.LEFT, padx=(0, 8))
        self._circle = self._led.create_oval(2, 2, 24, 24, fill=CLR_IDLE, outline='#9E9E9E')
        self._state_lbl = tk.Label(row, text='无压力', font=('Arial', 13), fg='#555')
        self._state_lbl.pack(side=tk.LEFT)

        # ── progress bar ──────────────────────────────────────────────────
        tk.Label(
            left, text='量程  0 ~ 5000 g', font=('Arial', 9), fg='#888'
        ).pack(pady=(14, 2))
        self._pbar = ttk.Progressbar(
            left, length=200, maximum=MAX_PRESSURE, mode='determinate'
        )
        self._pbar.pack(pady=(0, 2))

        ttk.Separator(left, orient='horizontal').pack(fill=tk.X, padx=18, pady=10)

        # ── stats ─────────────────────────────────────────────────────────
        sf = tk.LabelFrame(left, text=' 统计 ', padx=10, pady=6, font=('Arial', 10))
        sf.pack(fill=tk.X, padx=14)
        for text, attr in [('最大值', '_max_lbl'), ('最小值', '_min_lbl'), ('平均值', '_avg_lbl')]:
            r = tk.Frame(sf)
            r.pack(fill=tk.X, pady=1)
            tk.Label(r, text=text, width=5, anchor='w').pack(side=tk.LEFT)
            lbl = tk.Label(r, text='---', anchor='e', font=('Arial', 10, 'bold'), width=10)
            lbl.pack(side=tk.RIGHT)
            setattr(self, attr, lbl)

        ttk.Separator(left, orient='horizontal').pack(fill=tk.X, padx=18, pady=10)

        # ── buttons ───────────────────────────────────────────────────────
        bf = tk.Frame(left)
        bf.pack(pady=4)
        ttk.Button(bf, text='清空数据', command=self._clear, width=10).pack(side=tk.LEFT, padx=4)
        ttk.Button(bf, text='导出 CSV', command=self._export_csv, width=10).pack(side=tk.LEFT, padx=4)

    def _build_chart(self, parent):
        right = tk.Frame(parent, bd=1, relief=tk.GROOVE)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Try a clean grid style; fall back silently on older matplotlib
        for style in ('seaborn-v0_8-whitegrid', 'seaborn-whitegrid'):
            try:
                matplotlib.style.use(style)
                break
            except Exception:
                pass

        self._fig = Figure(dpi=96)
        self._ax = self._fig.add_subplot(111)
        self._ax.set_title('实时压力曲线（最近 100 个采样点）', fontsize=11)
        self._ax.set_xlabel('采样序号')
        self._ax.set_ylabel('压力 (g)')
        self._ax.set_xlim(0, MAX_POINTS)
        self._ax.set_ylim(0, MAX_PRESSURE + 100)
        self._ax.tick_params(labelsize=9)
        self._line, = self._ax.plot([], [], color=CLR_LINE, linewidth=1.8, antialiased=True)
        self._fig.tight_layout(pad=1.8)

        self._canvas = FigureCanvasTkAgg(self._fig, master=right)
        self._canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

    # ── serial port helpers ─────────────────────────────────────────────────

    def _refresh_ports(self):
        ports = SerialReader.list_ports()
        self._port_cb['values'] = ports
        if ports and not self._port_var.get():
            self._port_cb.current(0)

    def _toggle_connect(self):
        if self._reader and self._reader.is_alive():
            self._do_disconnect()
        else:
            self._do_connect()

    def _do_connect(self):
        port = self._port_var.get()
        if not port:
            messagebox.showwarning('提示', '请先选择串口')
            return
        self._reader = SerialReader(port)
        self._reader.start()
        self._conn_btn.config(text='断开')
        self._conn_lbl.config(text=f'● 已连接  {port}', fg='#2E7D32')

    def _do_disconnect(self):
        if self._reader:
            self._reader.stop()
            self._reader = None
        self._conn_btn.config(text='连接')
        self._conn_lbl.config(text='● 未连接', fg='#9E9E9E')

    def _on_error(self, msg):
        self._do_disconnect()
        short = msg[:40] + ('…' if len(msg) > 40 else '')
        self._conn_lbl.config(text=f'● 错误: {short}', fg='#C62828')

    # ── data handling ───────────────────────────────────────────────────────

    def _handle_data(self, data):
        pressure = data['pressure']
        state = data['state']
        ts = datetime.datetime.now()

        self._pressures.append(pressure)
        self._all_records.append(
            (ts.strftime('%Y-%m-%d %H:%M:%S.') + f'{ts.microsecond // 1000:03d}', pressure)
        )

        # pressure number + bar
        self._pres_lbl.config(text=f'{pressure:.1f}')
        self._pbar['value'] = min(pressure, MAX_PRESSURE)

        # status LED
        active = state in ('有压力', '触发')
        fill = CLR_ACTIVE if active else CLR_IDLE
        outline = '#2E7D32' if active else '#9E9E9E'
        self._led.itemconfig(self._circle, fill=fill, outline=outline)
        self._state_lbl.config(text=state, fg='#2E7D32' if active else '#555')

        # stats
        vals = list(self._pressures)
        self._max_lbl.config(text=f'{max(vals):.1f} g')
        self._min_lbl.config(text=f'{min(vals):.1f} g')
        self._avg_lbl.config(text=f'{sum(vals) / len(vals):.1f} g')

        self._chart_dirty = True

    def _update_chart(self):
        n = len(self._pressures)
        self._line.set_data(range(n), list(self._pressures))
        self._ax.set_xlim(0, max(n, MAX_POINTS))
        self._canvas.draw_idle()

    # ── poll loop (every 100 ms) ────────────────────────────────────────────

    def _poll(self):
        if self._reader:
            try:
                while True:
                    item = self._reader.data_queue.get_nowait()
                    if 'error' in item:
                        self._on_error(item['error'])
                        break
                    self._handle_data(item)
            except Exception:
                pass

        if self._chart_dirty:
            self._update_chart()
            self._chart_dirty = False

        self.after(100, self._poll)

    # ── actions ─────────────────────────────────────────────────────────────

    def _clear(self):
        self._pressures.clear()
        self._all_records.clear()
        self._pres_lbl.config(text='---')
        self._pbar['value'] = 0
        for attr in ('_max_lbl', '_min_lbl', '_avg_lbl'):
            getattr(self, attr).config(text='---')
        self._led.itemconfig(self._circle, fill=CLR_IDLE, outline='#9E9E9E')
        self._state_lbl.config(text='无压力', fg='#555')
        self._line.set_data([], [])
        self._canvas.draw_idle()

    def _export_csv(self):
        if not self._all_records:
            messagebox.showinfo('提示', '暂无数据可导出')
            return
        default = f"pressure_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        path = filedialog.asksaveasfilename(
            defaultextension='.csv',
            filetypes=[('CSV 文件', '*.csv'), ('所有文件', '*.*')],
            initialfile=default,
            title='保存压力数据',
        )
        if not path:
            return
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(['时间戳', '压力(g)'])
            w.writerows(self._all_records)
        messagebox.showinfo(
            '导出成功', f'已保存 {len(self._all_records)} 条记录\n{path}'
        )

    def on_close(self):
        self._do_disconnect()
        self.destroy()
