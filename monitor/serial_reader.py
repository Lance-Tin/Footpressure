import threading
import queue
import re
import serial
import serial.tools.list_ports


class SerialReader(threading.Thread):
    """Background thread: reads lines from a serial port and parses pressure data."""

    def __init__(self, port, baudrate=115200):
        super().__init__(daemon=True)
        self.port = port
        self.baudrate = baudrate
        self.data_queue = queue.Queue(maxsize=500)
        self._stop = threading.Event()

    # -- public API ----------------------------------------------------------

    def stop(self):
        self._stop.set()

    @staticmethod
    def list_ports():
        return sorted(p.device for p in serial.tools.list_ports.comports())

    # -- thread body ---------------------------------------------------------

    def run(self):
        try:
            with serial.Serial(self.port, self.baudrate, timeout=1) as ser:
                while not self._stop.is_set():
                    try:
                        raw = ser.readline()
                    except serial.SerialException as exc:
                        self._put({'error': str(exc)})
                        return
                    if not raw:
                        continue
                    line = raw.decode('utf-8', errors='replace').strip()
                    parsed = self._parse(line)
                    if parsed:
                        self._put(parsed)
        except serial.SerialException as exc:
            self._put({'error': str(exc)})
        except Exception as exc:
            self._put({'error': str(exc)})

    # -- helpers -------------------------------------------------------------

    def _put(self, item):
        try:
            self.data_queue.put_nowait(item)
        except queue.Full:
            pass

    @staticmethod
    def _parse(line):
        # Matches: "原始值:  873 | 压力:  1065.6g | 状态: 有压力"
        m = re.search(
            r'原始值:\s*(\d+).*?压力:\s*([\d.]+)g.*?状态:\s*(\S+)',
            line,
        )
        if m:
            return {
                'raw': int(m.group(1)),
                'pressure': float(m.group(2)),
                'state': m.group(3),
            }
        return None
