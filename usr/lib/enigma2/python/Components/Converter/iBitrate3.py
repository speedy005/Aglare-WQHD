from Components.Converter.Converter import Converter
from enigma import iServiceInformation, eServiceReference, eConsoleAppContainer
from Components.Element import cached
from Components.Converter.Poll import Poll


class iBitrate3(Poll, Converter, object):

    def __init__(self, type):
        Converter.__init__(self, type)
        Poll.__init__(self)
        self.poll_interval = 500
        self.poll_enabled = True
        self.container = eConsoleAppContainer()
        self.type = self.retval = type
        self.container.dataAvail.append(self.dataAvail)

    def dataAvail(self, str):
        try:
            str = str.decode()
            print(str)
            video, audio = str.split(' ')

            # Umrechnung der Video-Bitrate in Mbps, wenn sie größer als 1000 kbps ist
            video_kbps = int(video)  # Video-Bitrate in kbps
            audio_kbps = int(audio[:-1])  # Audio-Bitrate in kbps

            # Berechnung der Video-Bitrate in Mbps, wenn > 1000 kbps
            if video_kbps >= 1000:
                video_mbps = video_kbps / 1000.0  # In Mbps umrechnen
                self.retval = self.type.replace('%V', '{:.2f} Mbps'.format(video_mbps)).replace('%A', '{} kbps'.format(audio_kbps))
            else:
                self.retval = self.type.replace('%V', '{} kbps'.format(video_kbps)).replace('%A', '{} kbps'.format(audio_kbps))

            print(self.retval)
        except Exception as e:
            print('Fehler bei der Konvertierung der Bitraten', e)

    @cached
    def getText(self):
        service = self.source.service
        vpid = apid = dvbnamespace = tsid = onid = -1
        if service:
            serviceInfo = service.info()
            vpid = serviceInfo.getInfo(iServiceInformation.sVideoPID)
            apid = serviceInfo.getInfo(iServiceInformation.sAudioPID)
            adapter = 0
            demux = 0
            try:
                stream = service.stream()
                if stream:
                    streamdata = stream.getStreamingData()
                    if streamdata:
                        if 'demux' in streamdata:
                            demux = streamdata['demux']
                        if 'adapter' in streamdata:
                            adapter = streamdata['adapter']
            except:
                pass

            cmd = '/usr/bin/opbitrate ' + str(adapter) + ' ' + str(demux) + ' ' + str(vpid) + ' ' + str(apid)
            print(cmd)
            self.container.execute(cmd)
        return self.retval

    text = property(getText)
