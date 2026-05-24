import serial, time, re, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

port = 'COM3'
duration = 25

try:
    s = serial.Serial(port, 115200, timeout=2)
    print(f"Connected to {port} — {duration}s, apply pressure now...", flush=True)
    start = time.time()
    prev_raw = -1
    while time.time() - start < duration:
        raw_bytes = s.readline()
        if not raw_bytes:
            continue
        line = raw_bytes.decode('utf-8', errors='replace').strip()
        m = re.search(r'(\d+).*?([\d.]+)g', line)
        if m:
            adc = int(m.group(1))
            grams = float(m.group(2))
            change = f"  << CHANGED from {prev_raw}" if prev_raw != -1 and adc != prev_raw else ""
            print(f"ADC={adc:>4}  {grams:7.1f}g{change}", flush=True)
            prev_raw = adc
    s.close()
    print("Done.")
except Exception as e:
    print(f"ERROR: {e}")
