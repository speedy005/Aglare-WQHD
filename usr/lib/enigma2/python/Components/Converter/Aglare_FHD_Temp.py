# -*- coding: utf-8 -*-

# thanks to Madhouse
# mod lululla / german translation & Python 3 fix
from Components.Converter.Converter import Converter
from Components.Element import cached
from Components.Converter.Poll import Poll
from enigma import eConsoleAppContainer
import netifaces
import os


class Aglare_FHD_Temp(Poll, Converter):
    TEMPERATURE = 0
    HDDTEMP = 1
    CPULOAD = 2
    CPUSPEED = 3
    FANINFO = 4
    UPTIME = 5
    IPLOCAL = 6

    def __init__(self, type):
        Converter.__init__(self, type)
        Poll.__init__(self)
        self.container = eConsoleAppContainer()
        type = type.split(',')
        self.short_list = True
        self.list = []
        self.shortFormat = 'Short' in type
        if 'CPULoad' in type:
            self.type = self.CPULOAD
        elif 'CPUSpeed' in type:
            self.type = self.CPUSPEED
        elif 'Temperature' in type:
            self.type = self.TEMPERATURE
        elif 'Uptime' in type:
            self.type = self.UPTIME
        elif 'Iplocal' in type:
            self.type = self.IPLOCAL
        elif 'HDDTemp' in type:
            self.type = self.HDDTEMP
            self.hddtemp_output = ""
            self.hddtemp = 'Warte auf HDD-Daten...'
            self.container.appClosed.append(self.runFinished)
            self.container.dataAvail.append(self.dataAvail)
            self.container.execute('hddtemp -n -q /dev/sda')
        elif 'FanInfo' in type:
            self.type = self.FANINFO
        if 'HDDTemp' in type:
            self.poll_interval = 500
        else:
            self.poll_interval = 7000
        self.poll_enabled = True

    def dataAvail(self, strData):
        if isinstance(strData, bytes):
            strData = strData.decode('utf-8', 'ignore')
        self.hddtemp_output += strData

    def runFinished(self, retval):
        temp = self.hddtemp_output.strip()
        if 'No such file or directory' in temp or 'not found' in temp or temp == '':
            self.hddtemp = 'HDD Temp: N/A'
        else:
            try:
                temp_val = int(temp)
                if temp_val > 0:
                    self.hddtemp = 'HDD Temp: %d°C' % temp_val
                else:
                    self.hddtemp = 'HDD im Ruhezustand oder N/A'
            except Exception:
                self.hddtemp = 'HDD Temp: N/A'

    @cached
    def getText(self):
        text = ''
        if self.type == self.CPULOAD:
            cpuload = ''
            if os.path.exists('/proc/loadavg'):
                try:
                    with open('/proc/loadavg', 'r') as l:
                        load = l.readline(4)
                except Exception:
                    load = ''

                cpuload = load.replace('\n', '').replace(' ', '')
                return 'CPU-Last: %s' % cpuload

        if self.type == self.TEMPERATURE:
            systemp = ""
            cputemp = ""
            try:
                if os.path.exists("/proc/stb/sensors/temp0/value"):
                    with open("/proc/stb/sensors/temp0/value") as stemp:
                        systemp = "%s°C" % stemp.readline().replace("\n", "")
                elif os.path.exists("/proc/stb/fp/temp_sensor"):
                    with open("/proc/stb/fp/temp_sensor") as stemp:
                        systemp = "%s°C" % stemp.readline().replace("\n", "")
                if os.path.exists("/proc/stb/fp/temp_sensor_avs"):
                    with open("/proc/stb/fp/temp_sensor_avs") as ctemp:
                        cputemp = "%s°C" % ctemp.readline().replace("\n", "")
                elif os.path.exists("/sys/devices/virtual/thermal/thermal_zone0/temp"):
                    with open("/sys/devices/virtual/thermal/thermal_zone0/temp") as ctemp:
                        cputemp = "%s°C" % ctemp.read()[:2].replace("\n", "")
                elif os.path.exists("/proc/hisi/msp/pm_cpu"):
                    for line in open("/proc/hisi/msp/pm_cpu").readlines():
                        line = [x.strip() for x in line.strip().split(":")]
                        if line[0] in ("Tsensor"):
                            ctemp = line[1].split("=")
                            ctemp = line[1].split(" ")
                            cputemp = "%s°C" % ctemp[2]
            except Exception:
                pass
            if systemp == "" and cputemp == "":
                return "N/A"
            if systemp == "":
                return "%s" % cputemp
            if cputemp == "":
                return systemp
            return "%s" % cputemp

        if self.type == self.HDDTEMP:
            return self.hddtemp

        if self.type == self.IPLOCAL:
            try:
                PROTO = netifaces.AF_INET
                ifaces = netifaces.interfaces()
                if_addrs = [netifaces.ifaddresses(iface) for iface in ifaces]
                if_inet_addrs = [addr[PROTO] for addr in if_addrs if PROTO in addr]
                iface_addrs = [s["addr"] for a in if_inet_addrs for s in a if "addr" in s]
                ip_local = str(iface_addrs[1]) if len(iface_addrs) > 1 else str(iface_addrs[0])
            except Exception:
                ip_local = ''
            return ip_local

        if self.type == self.CPUSPEED:
            try:
                cpuspeed = 0
                for line in open('/proc/cpuinfo').readlines():
                    line = [x.strip() for x in line.strip().split(':')]
                    if line[0] == 'cpu MHz':
                        cpuspeed = '%1.0f' % float(line[1])

                if not cpuspeed:
                    try:
                        import binascii
                        cpuspeed = int(int(binascii.hexlify(open('/sys/firmware/devicetree/base/cpus/cpu@0/clock-frequency', 'rb').read()), 16) / 100000000) * 100
                    except Exception:
                        try:
                            cpuspeed = int(int(open('/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq').read()) / 1000)
                        except Exception:
                            cpuspeed = '-'

                return 'CPU-Takt: %s MHz' % cpuspeed
            except Exception:
                return ''

        if self.type == self.FANINFO:
            fs = ''
            fv = ''
            fp = ''
            try:
                if os.path.exists('/proc/stb/fp/fan_speed'):
                    with open('/proc/stb/fp/fan_speed', 'r') as f:
                        fs = str(f.readline().strip())
                if os.path.exists('/proc/stb/fp/fan_vlt'):
                    with open('/proc/stb/fp/fan_vlt', 'r') as f:
                        fv = str(int(f.readline().strip(), 16))
                if os.path.exists('/proc/stb/fp/fan_pwm'):
                    with open('/proc/stb/fp/fan_pwm', 'r') as f:
                        fp = str(int(f.readline().strip(), 16))
            except Exception:
                pass

            if fs == '':
                return 'Lüfter-Info: N/A'
            if self.shortFormat:
                return '%s U/min - %sV - P:%s' % (fs, fv, fp)
            return 'Drehzahl: %s U/min | Spannung: %sV | PWM: %s' % (fs, fv, fp)

        if self.type == self.UPTIME:
            try:
                with open('/proc/uptime', 'r') as up:
                    uptime_info = up.read().split()
            except Exception:
                return 'Laufzeit: N/A'

            if uptime_info:
                total_seconds = float(uptime_info[0])
                MINUTE = 60
                HOUR = MINUTE * 60
                DAY = HOUR * 24
                days_num = int(total_seconds // DAY)
                hours_num = int((total_seconds % DAY) // HOUR)
                minutes_num = int((total_seconds % HOUR) // MINUTE)
                seconds_num = int(total_seconds % MINUTE)

                uptime = ''
                if self.shortFormat:
                    uptime = '%dT %dStd %dMin %dSek' % (days_num, hours_num, minutes_num, seconds_num)
                else:
                    if days_num > 0:
                        uptime += '%d %s, ' % (days_num, 'Tag' if days_num == 1 else 'Tage')
                    if len(uptime) > 0 or hours_num > 0:
                        uptime += '%d Std., ' % hours_num
                    if len(uptime) > 0 or minutes_num > 0:
                        uptime += '%d Min.' % minutes_num
                return 'Laufzeit: %s' % uptime

        return text

    text = property(getText)

    def changed(self, what):
        if what[0] == self.CHANGED_POLL:
            self.downstream_elements.changed(what)