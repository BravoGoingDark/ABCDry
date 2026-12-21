"""Sample CPU and memory of the server listening on a local port (psutil).

  python sample_process.py <port> <seconds> <out.csv>

Writes one row per second: t, cpu_percent (summed over the process and its
children, 100 = one core), rss_mb, threads, open connections. Prints a summary.
"""
import csv
import statistics
import sys
import time

import psutil


def server_pid(port):
    for c in psutil.net_connections('tcp'):
        if c.laddr and c.laddr.port == port and c.status == psutil.CONN_LISTEN:
            return c.pid
    raise SystemExit(f'nothing listens on {port}')


def main(port, seconds, out):
    proc = psutil.Process(server_pid(int(port)))
    procs = [proc] + proc.children(recursive=True)
    for p in procs:
        p.cpu_percent(None)
    rows, t0 = [], time.time()
    while time.time() - t0 < float(seconds):
        time.sleep(1)
        cpu = rss = thr = conns = 0
        for p in procs:
            try:
                cpu += p.cpu_percent(None)
                rss += p.memory_info().rss
                thr += p.num_threads()
                conns += len(p.net_connections('tcp'))
            except psutil.NoSuchProcess:
                pass
        rows.append({'t': round(time.time() - t0, 1), 'cpu_percent': round(cpu, 1),
                     'rss_mb': round(rss / 2**20, 1), 'threads': thr, 'connections': conns})
    with open(out, 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    cpu = [r['cpu_percent'] for r in rows]
    rss = [r['rss_mb'] for r in rows]
    print(f'pid={proc.pid} samples={len(rows)} cpu% mean={statistics.mean(cpu):.0f} max={max(cpu):.0f} '
          f'rss MB start={rss[0]} end={rss[-1]} max={max(rss)} threads max={max(r["threads"] for r in rows)}')


if __name__ == '__main__':
    main(*sys.argv[1:4])
