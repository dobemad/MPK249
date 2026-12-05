# MPK249MX Port 4: the MPK249's 4th port (MIDIIN4 / MIDIOUT4, the one that takes SysEx) held by Live.
# Put it in a second Control Surface slot, input and output on port 4, next to MPK249MX on port 1.
# MPK249 Layouts and the MPK249MX script then send their SysEx through it (UDP on this computer):
# no program has to open port 4 while Live runs, so nothing is "not found" or busy.
from .MPK249MX_Port4 import MPK249MX_Port4


def create_instance(c_instance):
    return MPK249MX_Port4(c_instance)
