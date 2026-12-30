"""Runs the packer beside a watch on the machine. A hosted Mac has little memory: when it runs out, GitHub loses the machine and the log with it, and nobody learns which step it was.
So the packer runs at a lower priority than GitHub's own agent, its lines appear as they come, a line a minute tells memory, swap and disk, and it is stopped in time, with the step named."""
import os, re, shutil, signal, subprocess, time

LIMITS = dict(disk=4.0, swap=14.0, critical=180.0)   # GB free, GB of swap, seconds of critical memory pressure


def ask(*cmd):
    try: return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError): return ''


def sample(folder):
    """What the machine has now: disk free (GB), swap used (GB), memory pressure (1 normal, 2 warning, 4 critical), the largest processes"""
    m = re.search(r'used = ([\d.]+)M', ask('sysctl', '-n', 'vm.swapusage')); level = ask('sysctl', '-n', 'kern.memorystatus_vm_pressure_level')
    rows = sorted(((int(p[0]), os.path.basename(p[1].strip())) for l in ask('ps', '-axo', 'rss=,comm=').splitlines() if len(p := l.split(None, 1)) == 2 and p[0].isdigit()), reverse=True)[:3]
    return dict(disk=shutil.disk_usage(folder).free / 1e9, swap=float(m.group(1)) / 1024 if m else 0.0, level=int(level) if level.isdigit() else 1, top=', '.join(f'{n[:24]} {k / 1048576:.1f} GB' for k, n in rows))


def trouble(s, critical_for, left, limits=LIMITS):
    """Why the packer has to stop now, or None"""
    if s['disk'] < limits['disk']: return f'the disk is almost full ({s["disk"]:.1f} GB free)'
    if s['swap'] > limits['swap']: return f'memory ran out ({s["swap"]:.1f} GB of swap in use)'
    if critical_for > limits['critical']: return f'memory ran out (critical for {critical_for:.0f} s, {s["swap"]:.1f} GB of swap in use)'
    if left <= 0: return 'the job\'s time is almost over'


def run(cmd, log, folder, mask=str, say=print, look=sample, every=5, tell=60, deadline=None, env=None, grace=30, line=None):
    """Runs cmd with its output in log and on the screen. Returns (exit code, reason it was stopped or None)"""
    why, bad, told, step, tail = None, None, 0.0, 'starting', ''
    with open(log, 'wb') as out, open(log, 'rb') as back:
        p = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, env=env, start_new_session=True, preexec_fn=lambda: os.nice(10))

        def show(last=False):
            nonlocal step, tail
            text = tail + back.read().decode('utf-8', 'replace').replace('\r', '\n'); lines = text.split('\n'); tail = '' if last else lines.pop()
            for l in lines:
                if l.strip():
                    step = mask(l).strip()[:160]; say(mask(l)[:240], flush=True)
                    if line: line(l)

        def stop():
            for sig, wait in ((signal.SIGTERM, grace), (signal.SIGKILL, 10)):
                try: os.killpg(p.pid, sig)
                except ProcessLookupError: pass
                try: p.wait(wait); return
                except subprocess.TimeoutExpired: pass
        try:
            while True:
                try: p.wait(every); break
                except subprocess.TimeoutExpired: pass
                show(); s, now = look(folder), time.monotonic()
                bad = (bad or now) if s['level'] >= 4 else None
                if now - told >= tell:
                    told = now; say(f'  [machine] disk {s["disk"]:.0f} GB free, swap {s["swap"]:.1f} GB, memory pressure {s["level"]}; {s["top"]}', flush=True)
                if why := trouble(s, now - bad if bad else 0, deadline - time.time() if deadline else 1):
                    why += f'; last line: {step}'; stop(); break
        finally:
            if p.poll() is None: stop()
        show(True)
    return p.returncode, why
