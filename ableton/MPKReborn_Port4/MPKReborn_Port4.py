# Bridge between UDP on this computer and the MPK249's port 4.
#   "MPK249PING"                       -> answers "MPK249PONG" to the sender (the plugin checks the bridge)
#   "MPK249SYSEX\t<hex>\t<hex>..."     -> each hex string is one SysEx message (F0 ... F7), sent in order
#   "MPK249GOODBYE\t<hex>..."         -> SysEx kept and sent when Live closes (MPKReborn: give the display back)
#   "MPK249LISTEN"                     -> for 10 s the sender gets the keyboard's SysEx too (the plugin reads presets)
# SysEx coming from the keyboard on port 4 goes to UDP 47251 as "MPK249SYSEXIN\t<hex>".
from __future__ import absolute_import, print_function, unicode_literals
import socket
import time
import binascii
import traceback
from _Framework.ControlSurface import ControlSurface

BRIDGE_PORT = 47250
ANSWER_PORT = 47251
MESSAGES_PER_TICK = 3      # update_display runs every 100 ms: about 30 ms between messages, like the plugin


class MPKReborn_Port4(ControlSurface):

    def __init__(self, c_instance):
        super(MPKReborn_Port4, self).__init__(c_instance)
        self._queue = []
        self._goodbye = []
        self._sent = 0
        self._listeners = {}       # address -> time until it gets the keyboard's SysEx
        self._socket = None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.bind(('127.0.0.1', BRIDGE_PORT))
            s.setblocking(False)
            self._socket = s
            self.log_message('MPKReborn Port 4: listening on UDP %d' % BRIDGE_PORT)
        except Exception as e:
            self.log_message('MPKReborn Port 4: cannot listen on UDP %d (%s)' % (BRIDGE_PORT, e))
        self.show_message('MPKReborn Port 4: SysEx bridge ready')

    def disconnect(self):
        # Live is closing: no more ticks, so what is waiting and the goodbye go out now.
        try:
            self._read_socket()
            for message in self._queue + self._goodbye:
                self._send_midi(message)
            if self._goodbye:
                self.log_message('MPKReborn Port 4: goodbye sent')
        except Exception:
            pass
        self._queue = []
        if self._socket is not None:
            try:
                self._socket.close()
            except Exception:
                pass
            self._socket = None
        super(MPKReborn_Port4, self).disconnect()

    def update_display(self):
        super(MPKReborn_Port4, self).update_display()
        try:
            self._read_socket()
            for _ in range(MESSAGES_PER_TICK):
                if not self._queue:
                    break
                self._send_midi(self._queue.pop(0))
                self._sent += 1
        except Exception:
            self.log_message('MPKReborn Port 4: %s' % traceback.format_exc())

    def _read_socket(self):
        if self._socket is None:
            return
        for _ in range(64):
            try:
                data, sender = self._socket.recvfrom(65536)
            except (socket.error, OSError):
                return
            text = data.decode('ascii', 'ignore')
            if text.startswith('MPK249LISTEN'):
                self._listeners[sender] = time.time() + 10.0
            elif text.startswith('MPK249PING'):
                try:
                    self._socket.sendto(b'MPK249PONG', sender)
                except Exception:
                    pass
            elif text.startswith('MPK249SYSEX\t') or text.startswith('MPK249GOODBYE\t'):
                goodbye = text.startswith('MPK249GOODBYE\t')
                if goodbye:
                    self._goodbye = []
                for item in text.split('\t')[1:]:
                    item = item.strip()
                    if not item:
                        continue
                    message = tuple(bytearray(binascii.unhexlify(item)))
                    if len(message) >= 2 and message[0] == 0xF0 and message[-1] == 0xF7 \
                            and all(b < 0x80 for b in message[1:-1]):
                        (self._goodbye if goodbye else self._queue).append(message)
                    else:
                        self.log_message('MPKReborn Port 4: not a SysEx message, dropped')

    def handle_sysex(self, midi_bytes):
        # Answers of the keyboard (reads): for the plugin.
        try:
            if self._socket is not None:
                text = 'MPK249SYSEXIN\t' + binascii.hexlify(bytearray(midi_bytes)).decode('ascii')
                self._socket.sendto(text.encode('ascii'), ('127.0.0.1', ANSWER_PORT))
                now = time.time()
                for address, until in list(self._listeners.items()):
                    if until < now:
                        del self._listeners[address]
                    else:
                        self._socket.sendto(text.encode('ascii'), address)
        except Exception:
            pass
