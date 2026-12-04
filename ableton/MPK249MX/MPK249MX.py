# Custom script for the Akai MPK249 in AbletonLive
# HYBRID v7 (Live 11) + LOOP functionality + Navigation - REFACTORED
# Based on the MPK261MX script by maxcloutier13
# (https://github.com/maxcloutier13/AbletonLive10_MPK261_MIDIRemoteScript), much modified
# for the MPK249 by dobemad.
# + Layout follow: selecting a track that holds the "MPK249 Layouts" plugin puts its layout on the keyboard
# + Parameter display: the name and value of the parameter you turn are shown in Live's status bar
#   and sent to the "MPK249 Layouts" plugin, which writes them on the keyboard's screen

from __future__ import with_statement
import Live
import socket
from _Framework.ControlSurface import ControlSurface
from _Framework.Layer import Layer
from _Framework.InputControlElement import MIDI_CC_TYPE, MIDI_NOTE_TYPE
from _Framework.SliderElement import SliderElement
from _Framework.EncoderElement import EncoderElement
from _Framework.ButtonElement import ButtonElement
from _Framework.ButtonMatrixElement import ButtonMatrixElement
from _Framework.MixerComponent import MixerComponent
from _Framework.DeviceComponent import DeviceComponent
from _Framework.TransportComponent import TransportComponent
from _Framework.DrumRackComponent import DrumRackComponent
from _Framework.MidiMap import MidiMap as MidiMapBase
from _Framework.MidiMap import make_button, make_encoder

# Global variable to track overdub state
_overdub_flag = 0

# Custom make_encoder function to use RELATIVE knobs
def make_encoder(name, channel, number, midi_message_type):
    return EncoderElement(midi_message_type, channel, number, Live.MidiMap.MapMode.relative_two_compliment, name=name)

class MidiMap(MidiMapBase):
    def __init__(self, *a, **k):
        super(MidiMap, self).__init__(*a, **k)
        self.add_button('Play', 0, 118, MIDI_CC_TYPE)
        self.add_button('Record', 0, 119, MIDI_CC_TYPE)
        self.add_button('Stop', 0, 117, MIDI_CC_TYPE)
        self.add_button('Loop', 0, 114, MIDI_CC_TYPE)
        self.add_matrix('Encoders', make_encoder, 0, [[22, 23, 24, 25, 26, 27, 28, 29]], MIDI_CC_TYPE)
        self.add_matrix('Drum_Pads', make_button, 1, [[81, 83, 84, 86],[74, 76, 77, 79], [67, 69, 71, 72],[60, 62, 64, 65]], MIDI_NOTE_TYPE)

class MPK249MX(ControlSurface):
    def __init__(self, *a, **k):
        super(MPK249MX, self).__init__(*a, **k)
        self.show_message("----------= MPK249 HYBRID (Refactored + Nav) + LAYOUT FOLLOW LOADING =----------")
        
        self._is_arrangement_view_active = False

        with self.component_guard():
            midimap = MidiMap()
            mixer_size = 24
            
            # --- Pulsanti di navigazione ---
            self._UpButton = ButtonElement(False, MIDI_CC_TYPE, 0, 88, name='UpButton')
            self._DownButton = ButtonElement(False, MIDI_CC_TYPE, 0, 89, name='DownButton')
            self._LeftButton = ButtonElement(False, MIDI_CC_TYPE, 0, 20, name='LeftButton')
            self._RightButton = ButtonElement(False, MIDI_CC_TYPE, 0, 21, name='RightButton')
            
            # Listeners per la navigazione
            self._UpButton.add_value_listener(self._move_up)
            self._DownButton.add_value_listener(self._move_down)
            self._LeftButton.add_value_listener(self._move_left)
            self._RightButton.add_value_listener(self._move_right)

            # --- DEFINIZIONE CONTROLLI HARDWARE (Refactored) ---
            encoders = [EncoderElement(MIDI_CC_TYPE, bank + 1, 22 + i, Live.MidiMap.MapMode.relative_two_compliment, name='Encoder_' + str(bank * 8 + i)) for bank in range(3) for i in range(8)]
            arm_buttons = [ButtonElement(False, MIDI_CC_TYPE, bank + 1, 32 + i, name='Arm_Button_' + str(bank * 8 + i)) for bank in range(3) for i in range(8)]
            volume_sliders = [SliderElement(MIDI_CC_TYPE, bank, 12 + i, name='Volume_Slider_' + str(bank * 8 + i)) for bank in range(3) for i in range(8)]

            # --- INIZIALIZZAZIONE COMPONENTI ---
            drum_rack = DrumRackComponent(name='Drum_Rack', is_enabled=False, layer=Layer(pads=midimap['Drum_Pads']))
            drum_rack.set_enabled(True)
            
            transport = TransportComponent(name='Transport', is_enabled=False, layer=Layer(play_button=midimap['Play'], stop_button=midimap['Stop'], loop_button=midimap['Loop']))
            transport.set_enabled(True)
            
            self._BackButton = ButtonElement(False, MIDI_CC_TYPE, 0, 116, name='BackButton')
            self._FwdButton = ButtonElement(False, MIDI_CC_TYPE, 0, 115, name='FwdButton')
            self._BackButton.add_value_listener(self._on_arrangement_view_button_pressed)
            self._FwdButton.add_value_listener(self._on_session_view_button_pressed)
            
            self._device = DeviceComponent(name='Device', is_enabled=False, layer=Layer(parameter_controls=midimap['Encoders']), device_selection_follows_track_selection=True)
            self.set_device_component(self._device)
            self._device.set_enabled(True)
            
            self._mixer = MixerComponent(mixer_size, name='Mixer', is_enabled=False)
            
            self._record_button = midimap['Record']
            self._record_button.add_value_listener(self._on_record_button_pressed)

            # --- ASSEGNAZIONE LAYER AL MIXER (Refactored with a loop) ---
            for i in range(mixer_size):
                self._mixer.channel_strip(i).layer = Layer(
                    volume_control=volume_sliders[i],
                    arm_button=arm_buttons[i],
                    pan_control=encoders[i]
                )
            
            self._mixer.set_enabled(True)

        # --- LAYOUT FOLLOW (MPK249 Layouts plugin) ---
        self.song().view.add_selected_track_listener(self._mx_on_selected_track_changed)

        # --- PARAMETER DISPLAY ---
        # The knobs and faders are mapped by Live itself, so the script never sees their
        # MIDI: it watches the mapped parameters instead (update_display runs every 100 ms).
        self._mx_watched = [midimap['Encoders'].get_button(i, 0) for i in range(8)] + encoders + volume_sliders
        self._mx_seen = {}
        self._mx_socket = None
        self._mx_error_logged = False

    # --- Parameter display ---
    DISPLAY_PORT = 47249   # UDP port on this computer where the MPK249 Layouts plugin listens

    def update_display(self):
        super(MPK249MX, self).update_display()
        try:
            self._mx_watch_parameters()
        except Exception as e:
            if not self._mx_error_logged:
                self._mx_error_logged = True
                self.log_message('MPK249MX parameter display: %s' % e)

    def _mx_watch_parameters(self):
        moved = None
        for i, element in enumerate(self._mx_watched):
            getter = getattr(element, 'mapped_parameter', None)
            parameter = getter() if getter is not None else getattr(element, '_parameter_to_map_to', None)
            if parameter is None:
                self._mx_seen.pop(i, None)
                continue
            key = getattr(parameter, '_live_ptr', id(parameter))
            value = parameter.value
            old = self._mx_seen.get(i)
            self._mx_seen[i] = (key, value)
            if old is None or old[0] != key or old[1] == value:
                continue          # new mapping (bank or device changed) or no change
            if getattr(parameter, 'automation_state', 0) == 1:
                continue          # moved by its automation, not by you
            moved = parameter
        if moved is not None:
            self._mx_show_parameter(moved)

    def _mx_show_parameter(self, parameter):
        owner = parameter.canonical_parent
        if not isinstance(owner, Live.Device.Device):
            owner = getattr(owner, 'canonical_parent', owner)    # mixer: the track
        value_text = parameter.str_for_value(parameter.value)
        self.show_message('%s  |  %s: %s' % (owner.name, parameter.name, value_text))
        span = parameter.max - parameter.min
        value127 = int(round(127.0 * (parameter.value - parameter.min) / span)) if span > 0 else 0
        self._mx_send_display(parameter.name, value_text, value127)

    def _mx_send_display(self, name, value_text, value127):
        # One small UDP packet to the plugin: "MPK249PARAM\t<name>\t<value text>\t<0-127>".
        # Nobody listening = nothing happens.
        try:
            if self._mx_socket is None:
                self._mx_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            text = u'MPK249PARAM\t%s\t%s\t%d' % (name, value_text, value127)
            self._mx_socket.sendto(text.encode('utf-8'), ('127.0.0.1', self.DISPLAY_PORT))
        except Exception as e:
            if not self._mx_error_logged:
                self._mx_error_logged = True
                self.log_message('MPK249MX parameter display: %s' % e)

    # Funzioni per cambiare vista
    def _on_arrangement_view_button_pressed(self, value):
        if value != 0:
            self._is_arrangement_view_active = True
            self.application().view.show_view('Arranger')

    def _on_session_view_button_pressed(self, value):
        if value != 0:
            self._is_arrangement_view_active = False
            self.application().view.show_view('Session')

    # Funzione IBRIDA per il tasto Record
    def _on_record_button_pressed(self, value):
        global _overdub_flag
        if value != 0:
            if self._is_arrangement_view_active:
                self.song().record_mode = not self.song().record_mode
            else:
                _current_slot = self.song().view.highlighted_clip_slot
                if _current_slot:
                    if not _current_slot.is_playing and not _current_slot.is_recording:
                        _current_slot.fire()
                    elif _current_slot.is_playing and not _current_slot.is_recording:
                        self.song().overdub = True
                        _overdub_flag = 1
                    elif _current_slot.is_playing and _current_slot.is_recording and _overdub_flag == 1:
                        self.song().overdub = False
                        _overdub_flag = 0
                    else:
                         _current_slot.fire()
    
    # --- METODI PER LA NAVIGAZIONE (Aggiunti) ---
    def _move_clipslot(self, up):
        scene = self.song().view.selected_scene
        scenes = self.song().scenes
        max_scenes = len(scenes)
        for i in range(max_scenes):
            if scene == scenes[i]:
                if up and i > 0: # Aggiunto controllo per non andare "fuori" dalla lista
                    self.song().view.selected_scene = scenes[i-1]
                elif not up and i < max_scenes - 1: # Aggiunto controllo
                    self.song().view.selected_scene = scenes[i+1]
                break # Trovato, usciamo dal ciclo

    def _move_track(self, left):
        track = self.song().view.selected_track
        tracks = self.get_all_tracks(only_visible=True)
        max_tracks = len(tracks)
        for i in range(max_tracks):
            if track == tracks[i]:
                if left and i > 0: # Aggiunto controllo
                    self.song().view.selected_track = tracks[i-1]
                elif not left and i < max_tracks - 1: # Aggiunto controllo
                    self.song().view.selected_track = tracks[i+1]
                break

    def get_all_tracks(self, only_visible=False):
        tracks = []
        for track in self.song().tracks:
            if not only_visible or track.is_visible:
                tracks.append(track)
        return tracks
        
    def _move_up(self, value):
        if value > 0:
            self._move_clipslot(True)
            
    def _move_down(self, value):
        if value > 0:
            self._move_clipslot(False)
            
    def _move_left(self, value):
        if value > 0:
            self._move_track(True)
    
    def _move_right(self, value):
        if value > 0:
            self._move_track(False)

    # --- LAYOUT FOLLOW ---------------------------------------------------------
    # When a track is selected, look for the MPK249 Layouts plugin on it and press its
    # "Send now" parameter: the plugin sends that track's layout to the keyboard (port 4).
    # Tracks without the plugin leave the keyboard as it is.
    def _all_devices(self, devices):
        # Also look inside Instrument/MIDI racks.
        for device in devices:
            yield device
            if getattr(device, 'can_have_chains', False):
                for chain in device.chains:
                    for inner in self._all_devices(chain.devices):
                        yield inner

    def _layouts_send_parameter(self, track):
        for device in self._all_devices(track.devices):
            label = (device.class_name + ' ' + device.class_display_name + ' ' + device.name).upper()
            if 'MPK249' not in label or 'LAYOUT' not in label:
                continue
            for parameter in device.parameters:
                if parameter.name.strip().upper() == 'SEND NOW':
                    return parameter
            message = 'MPK249MX: plugin found on %s but no "Send now" parameter (%s)' % (track.name, ', '.join(p.name for p in device.parameters))
            self.show_message(message)
            self.log_message(message)
            return False
        return None

    def _mx_on_selected_track_changed(self):
        track = self.song().view.selected_track
        if track is None:
            return
        parameter = self._layouts_send_parameter(track)
        if parameter is False:
            return
        if parameter is None:
            names = ', '.join('%s/%s/%s' % (d.class_name, d.class_display_name, d.name) for d in track.devices)
            self.show_message('MPK249MX: track %s, no MPK249 Layouts [%s]' % (track.name, names))
            self.log_message('MPK249MX layout follow: no MPK249 Layouts on %s [%s]' % (track.name, names))
            return
        self.show_message('MPK249MX: sending layout of track %s' % track.name)
        # Live does not allow changes from inside a listener: do it on the next tick.
        self.schedule_message(1, self._press_send, parameter)

    def _press_send(self, parameter):
        try:
            # Off then on: the plugin reacts to the change to "on".
            parameter.value = parameter.min
            parameter.value = parameter.max
            self.schedule_message(2, self._release_send, parameter)
        except Exception as e:
            self.log_message('MPK249MX layout follow: %s' % e)

    def _release_send(self, parameter):
        try:
            parameter.value = parameter.min
        except Exception:
            pass

    def disconnect(self):
        self.song().view.remove_selected_track_listener(self._mx_on_selected_track_changed)
        if self._mx_socket is not None:
            self._mx_socket.close()
            self._mx_socket = None
        self._record_button.remove_value_listener(self._on_record_button_pressed)
        self._BackButton.remove_value_listener(self._on_arrangement_view_button_pressed)
        self._FwdButton.remove_value_listener(self._on_session_view_button_pressed)
        
        # Aggiunta la disconnessione per i pulsanti di navigazione
        self._UpButton.remove_value_listener(self._move_up)
        self._DownButton.remove_value_listener(self._move_down)
        self._LeftButton.remove_value_listener(self._move_left)
        self._RightButton.remove_value_listener(self._move_right)

        super(MPK249MX, self).disconnect()