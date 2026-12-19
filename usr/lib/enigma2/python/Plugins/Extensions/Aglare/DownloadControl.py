#!/usr/bin/python
__author__ = "Lululla"
__copyright__ = "AGP Team"

import threading

from Screens.MessageBox import MessageBox
from twisted.internet import reactor  # type: ignore

from . import _
poster_auto_db = None
backdrop_auto_db = None
poster_lock = threading.Lock()
backdrop_lock = threading.Lock()


def startPosterAutoDB(providers, session=None):
    from Components.Renderer.AglarePoster import PosterAutoDB

    global poster_auto_db
    with poster_lock:
        try:
            if session and not hasattr(session, "open"):
                raise AttributeError("No Valid Session for l'UI")

            if poster_auto_db and poster_auto_db.is_alive():
                poster_auto_db.stop()
                poster_auto_db.join(2.0)

            poster_auto_db = PosterAutoDB(providers=providers)
            poster_auto_db.daemon = True
            poster_auto_db.start()
            poster_auto_db._execute_immediate_scan()

        except Exception as e:
            if session:
                reactor.callFromThread(
                    session.open,
                    MessageBox,
                    _("Download error: {}").format(str(e)),
                    MessageBox.TYPE_ERROR,
                )
            print(f"PosterAutoDB init error: {e!s}")
            raise


def startBackdropAutoDB(providers, session=None):
    from Components.Renderer.AglareBackdrop import BackdropAutoDB

    global backdrop_auto_db
    with backdrop_lock:
        try:
            if session and not hasattr(session, "open"):
                raise AttributeError("No Valid Session for l'UI")

            if backdrop_auto_db and backdrop_auto_db.is_alive():
                backdrop_auto_db.stop()
                backdrop_auto_db.join(2.0)

            backdrop_auto_db = BackdropAutoDB(providers=providers)
            backdrop_auto_db.daemon = True
            backdrop_auto_db.start()
            backdrop_auto_db._execute_immediate_scan()
        except Exception as e:
            print(f"BackdropAutoDB init error: {e!s}")
            if session:
                reactor.callFromThread(
                    session.open,
                    MessageBox,
                    _("Download error: {}").format(str(e)),
                    MessageBox.TYPE_ERROR,
                )
            raise
