"""Live effects: pictures computed on the PC many times a second and streamed. Nothing is stored in the keyboard."""
import threading
import time

from .base import Engine, LiveError, Option, to_screen
from .effects import Aurora, Comet, Fire, Gradient, Lava, Plasma, Rain, Starfield

ENGINES = {e.id: e for e in (Aurora, Fire, Plasma, Rain, Starfield, Lava, Comet, Gradient)}


class Player:
    """Runs one engine on its own thread and hands each frame to send_frame."""

    def __init__(self, engine, send_frame, on_error=None):
        self.engine, self.send_frame, self.on_error = engine, send_frame, on_error
        self._quit = threading.Event()
        self._thread = threading.Thread(target=self._run, name="live-effects", daemon=True)

    @property
    def running(self):
        return self._thread.is_alive() and not self._quit.is_set()

    def start(self):
        self._thread.start()

    def stop(self):
        self._quit.set()
        if self._thread.is_alive() and self._thread is not threading.current_thread():
            self._thread.join()

    def _run(self):
        error, begun, gap = None, time.monotonic(), 1 / self.engine.fps
        try:
            self.engine.start()
            due = begun
            while not self._quit.wait(max(due - time.monotonic(), 0)):
                now = time.monotonic()
                due = max(due + gap, now + 0.01)        # never catch up in a burst
                self.send_frame(self.engine.frame(now - begun))
        except Exception as e:
            error = str(e) or type(e).__name__
        finally:
            self.engine.stop()
        stopped = self._quit.is_set()
        self._quit.set()
        if error and not stopped and self.on_error:
            self.on_error(error)


__all__ = ["ENGINES", "Engine", "LiveError", "Option", "Player", "to_screen"]
