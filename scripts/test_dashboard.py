"""Run the React workflow against an isolated loopback API and temporary SQLite."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time

import uvicorn

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as folder, socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        origin = f'http://127.0.0.1:{listener.getsockname()[1]}'
        os.environ.update(
            LLM_PROVIDER='mock', APPROVAL_API_TOKEN='', PLATFORM_DIR=str(ROOT / 'platform'),
            DATABASE_URL=f"sqlite:///{Path(folder) / 'test.db'}",
            VITE_API_URL=origin, TRACEROOT_TEST_ORIGIN=origin,
        )
        sys.path.insert(0, str(ROOT / 'backend'))
        server = uvicorn.Server(uvicorn.Config('app.main:app', log_level='warning', loop='asyncio'))
        worker = threading.Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 30
            while not server.started:
                if not worker.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError('Local API failed to start')
                time.sleep(0.05)
            subprocess.run(['npm', 'test', '--', 'tests/dashboard.test.tsx'], cwd=ROOT, check=True)
        finally:
            server.should_exit = True
            worker.join(timeout=10)


if __name__ == '__main__':
    main()
