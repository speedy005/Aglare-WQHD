"""Separate labels for one shared iBitrate3 result. No process or timer here."""
from Components.Converter.Converter import Converter
from enigma import iPlayableService


class AglareWQHDBitrate(Converter):
    def __init__(self, mode):
        super().__init__(mode)
        self._index = {"Video": 0, "Audio": 1}[mode]
        self.text = ""
        self._discard = False

    def doSuspend(self, suspended):
        if suspended:
            self.text = ""
            self._discard = True

    def changed(self, what):
        if what[0] == self.CHANGED_CLEAR or (
            what[0] == self.CHANGED_SPECIFIC and what[1] in (
                iPlayableService.evStart, iPlayableService.evEnd
            )
        ):
            self.text = ""
            self._discard = True
        elif what[0] == self.CHANGED_POLL:
            # One @cached read per poll starts the next native measurement.
            # The returned value belongs to the previous measurement.
            pair = self.source.text or ""
            video, separator, audio = pair.partition("|")
            value = (video, audio)[self._index].strip()
            self.text = value if separator and "%" not in value and not self._discard else ""
            self._discard = False
        super().changed(what)
