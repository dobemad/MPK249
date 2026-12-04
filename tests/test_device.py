import pytest

from mpk2_device import (preset_request, global_read_request, global_write_message, save_globals_message,
                         parse_identity, parse_write_ack, firmware_is_old, decode_globals, encode_global,
                         GLOBAL_READ_SIZE)

# Identity reply of a real MPK261 (35 bytes): model 0x25, OS bytes 01 00 00, port 4, serial number.
IDENTITY_261 = bytes.fromhex("f07e00060247250019000100000000127f7f" "41313231303131353537323530373700f7")


def test_requests():
    assert preset_request(8) == [0xF0, 0x47, 0x00, 0x24, 0x12, 0x00, 0x01, 0x08, 0xF7]
    assert preset_request(30, 0x25)[3] == 0x25
    with pytest.raises(ValueError): preset_request(0)
    assert global_read_request() == [0xF0, 0x47, 0x00, 0x24, 0x20, 0x00, 0x03, GLOBAL_READ_SIZE, 0, 0, 0xF7]
    # same bytes as the "change preset" message the app already uses (preset 10)
    assert global_write_message(0x01, [9]) == [0xF0, 0x47, 0x00, 0x24, 0x30, 0x00, 0x04, 0x01, 0x00, 0x01, 0x09, 0xF7]
    assert save_globals_message(50) == [0xF0, 0x47, 0x00, 0x24, 0x7B, 0x00, 0x01, 50, 0xF7]


def test_identity():
    info = parse_identity(IDENTITY_261)
    assert info["model"] == "MPK261" and info["version_text"] == "1.00" and info["serial"] == "A12101155725077"
    assert firmware_is_old(info["version"]) and not firmware_is_old((1, 0, 2))
    assert parse_identity(bytes.fromhex("f0470024100c0bf7")) is None


def test_ack():
    assert parse_write_ack(bytes.fromhex("f0470024380004010001" "00f7")) == (1, 0)


def test_globals_round_trip():
    block = bytearray(GLOBAL_READ_SIZE)
    block[2], block[3], block[5], block[6], block[7], block[8], block[9], block[0x0B], block[0x0C] = 50, 4, 3, 0x3C, 0x14, 0x0A, 0x0A, 3, 1
    g = decode_globals(block)
    assert g["pad_sensitivity"] == 5 and g["kb_curve"] == 10 and g["kb_gain"] == 0 and g["white_sens"] == -10
    assert g["pad_curve"] == "Linear" and g["clock_source"] == "External" and g["contrast"] == 50
    for k, v in g.items():
        addr, b = encode_global(k, v)
        assert block[addr] == b
    with pytest.raises(ValueError): encode_global("pad_threshold", 11)
