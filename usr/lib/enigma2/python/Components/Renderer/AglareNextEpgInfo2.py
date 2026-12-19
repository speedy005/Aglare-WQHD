# <widget source="ServiceEvent" render="AglareNextEpgInfo2" position="970,670" size="920,280" zPosition="3" font="Regular; 26" transparent="1" backgroundColor="background" NumberOfItems="12" timeColor="yellow" />

from Components.VariableText import VariableText
from Components.Renderer.Renderer import Renderer
from enigma import eLabel, eEPGCache, eServiceReference
from time import localtime, strftime

try:
    from gettext import pgettext
except ImportError:
    def pgettext(context, message):
        return message


class AglareNextEpgInfo2(Renderer, VariableText):

    def __init__(self):
        Renderer.__init__(self)
        VariableText.__init__(self)
        self.epgcache = eEPGCache.getInstance()
        self.numberOfItems = 1
        self.hideLabel = 0
        self.numOfSpaces = 1

    GUI_WIDGET = eLabel

    def changed(self, what):
        self.text = ''
        reference = self.source.service
        info = reference and self.source.info
        currentEvent = self.source.getCurrentEvent()

        if not reference or not info or currentEvent is None:
            return

        # NATIVE ENIGMA2 FARBCODIERUNG (Format: \\c00RRGGBB)
        COLOR_LABEL = "\\c0000FF00"  # Grün für das "Next:" Label
        COLOR_TIME = "\\c000000FF"   # Blau für die Uhrzeit
        COLOR_DESC = "\\c00FF0000"   # Rot für die Event-Beschreibung

        spaces = ' ' * self.numOfSpaces
        text_lines = []

        try:
            self.epgcache.startTimeQuery(
                eServiceReference(reference.toString()),
                currentEvent.getBeginTime() + currentEvent.getDuration()
            )
        except Exception:
            return

        # 1. "Next:" Label hinzufügen (falls nicht versteckt)
        if not self.hideLabel:
            label_text = pgettext("now/next: 'next' event label", 'Next:')
            text_lines.append('%s%s' % (COLOR_LABEL, label_text))

        # 2. EPG Einträge auslesen und formatieren
        for x in range(self.numberOfItems):
            event = self.epgcache.getNextTimeEntry()
            if event is None:
                break

            event_time = strftime('%H:%M', localtime(event.getBeginTime()))
            event_name = event.getEventName()

            # Zeit und Beschreibung über native Enigma2-Steuerzeichen trennen
            line = '%s%s%s%s%s' % (
                COLOR_TIME,
                event_time,
                spaces,
                COLOR_DESC,
                event_name
            )
            text_lines.append(line)

        # Alle Zeilen mit einem Zeilenumbruch zusammenfügen
        self.text = '\n'.join(text_lines)

    def applySkin(self, desktop, parent):
        attribs = []
        for attrib, value in self.skinAttributes:
            if attrib == 'NumberOfItems':
                self.numberOfItems = int(value)
                attribs.append((attrib, value))
            elif attrib == 'noLabel':
                self.hideLabel = int(value)
                attribs.append((attrib, value))
            elif attrib == 'numOfSpaces':
                self.numOfSpaces = int(value)
                attribs.append((attrib, value))
        
        for attrib, value in attribs:
            self.skinAttributes.remove((attrib, value))
            
        return Renderer.applySkin(self, desktop, parent)
