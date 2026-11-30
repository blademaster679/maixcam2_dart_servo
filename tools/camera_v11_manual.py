"""Verified OS04A10 manual profile using the board-matched ISP ABI bridge."""
import ctypes
from functools import lru_cache
import math
from pathlib import Path

EXPOSURE_US = 2500
GAIN_Q10 = 1024
FIELDS = ('ae_enabled', 'manual_exposure_us', 'manual_again_q10', 'manual_dgain_q10',
          'manual_isp_gain_q10', 'manual_lcg', 'manual_total_gain_q10', 'manual_sensor_gain_q10',
          'status_exposure_us', 'status_again_q10', 'status_dgain_q10', 'status_isp_gain_q10',
          'status_lcg', 'status_total_gain_q10', 'status_sensor_gain_q10', 'fps_q10')


@lru_cache(maxsize=1)
def native(base):
    # Call only after importing MaixPy: its extension loads the ISP dependencies.
    if 'V3.0.0_20250319114413' not in Path('/proc/ax_proc/version').read_text():
        raise RuntimeError('Manual profile requires the matching MSP V3.0.0_20250319114413')
    library = ctypes.CDLL(str(Path(base) / 'camera_v11_isp.so'))
    library.camera_v11_set_manual.argtypes = [ctypes.c_uint32] * 3
    library.camera_v11_set_manual.restype = ctypes.c_int
    library.camera_v11_get_manual.argtypes = [ctypes.POINTER(ctypes.c_uint32), ctypes.c_uint32]
    library.camera_v11_get_manual.restype = ctypes.c_int
    return library


def reg(cam, address):
    value = cam.read_reg(address)
    if value < 0:
        raise RuntimeError('Sensor read failed at %#x' % address)
    return value


def timing(cam):
    addresses = (0x0322, 0x0323, 0x0324, 0x0325, 0x0328, 0x032a, 0x032f,
                 0x380c, 0x380d, 0x380e, 0x380f)
    r = {address: reg(cam, address) for address in addresses}
    pre = (1, 1.5, 2, 2.5, 3, 4, 6, 8)[r[0x0323] & 7]
    div = (1, 1.5, 2, 2.5, 3, 3.5, 4, 5)[r[0x032a] & 7]
    sclk = (24000000 / ((r[0x0322] & 1) + 1) / pre *
            ((r[0x0324] & 3) * 256 + r[0x0325]) /
            ((r[0x032f] & 15) + 1) / ((r[0x0328] & 15) + 1) / div)
    hts, vts = r[0x380c] * 256 + r[0x380d], r[0x380e] * 256 + r[0x380f]
    if not sclk or not hts or not vts:
        raise RuntimeError('Invalid sensor timing readback')
    return {'xclk_hz_assumed': 24000000, 'sclk_hz': sclk, 'hts': hts, 'vts': vts,
            'line_us': hts * 1e6 / sclk}


def read_manual(cam, base, sensor_timing):
    words = (ctypes.c_uint32 * 16)()
    rc = native(str(base)).camera_v11_get_manual(words, 16)
    if rc:
        raise RuntimeError('ISP manual-state read failed: %d' % rc)
    state = dict(zip(FIELDS, words))
    r = {address: reg(cam, address) for address in
         (0x376c, 0x3501, 0x3502, 0x3508, 0x3509, 0x350a, 0x350b, 0x350c)}
    state['sensor_registers'] = {hex(k): v for k, v in r.items()}
    state['sensor_conversion'] = 'lcg' if r[0x376c] & 0x70 == 0x70 else 'other'
    state['sensor_exposure_lines'] = r[0x3501] * 256 + r[0x3502]
    # The official linear-mode driver uses a 0.3-line integration offset.
    state['sensor_exposure_us_estimate'] = (state['sensor_exposure_lines'] + 0.3) * sensor_timing['line_us']
    state['sensor_again_q10'] = (((r[0x3508] & 31) * 256) + (r[0x3509] & 0xf0)) * 4
    state['sensor_dgain_q10'] = (r[0x350a] & 15) * 1024 + r[0x350b] * 4 + (r[0x350c] >> 6)
    state['requested_exposure_us'] = EXPOSURE_US
    state['requested_gain_x'] = 1
    state['requested_conversion'] = 'lcg'
    tolerance = math.ceil(sensor_timing['line_us'])
    unity = ('manual_again_q10', 'manual_dgain_q10', 'manual_isp_gain_q10',
             'manual_total_gain_q10', 'manual_sensor_gain_q10', 'status_again_q10',
             'status_dgain_q10', 'status_isp_gain_q10', 'status_total_gain_q10',
             'status_sensor_gain_q10', 'sensor_again_q10', 'sensor_dgain_q10')
    state['verified'] = (state['ae_enabled'] == 0 and state['manual_lcg'] == state['status_lcg'] == 1
                         and state['sensor_conversion'] == 'lcg'
                         and all(state[key] == GAIN_Q10 for key in unity)
                         and all(abs(state[key] - EXPOSURE_US) <= tolerance for key in
                                 ('manual_exposure_us', 'status_exposure_us', 'sensor_exposure_us_estimate')))
    return state


def configure_manual(cam, base):
    identity = (reg(cam, 0x300a) << 16) | (reg(cam, 0x300b) << 8) | reg(cam, 0x300c)
    if identity != 0x530441:
        raise RuntimeError('Manual profile requires OS04A10 chip ID 0x530441')
    sensor_timing = timing(cam)
    for _ in range(5):
        if cam.read(block_ms=2000) is None:
            raise RuntimeError('Empty image during camera warmup')
    rc = native(str(base)).camera_v11_set_manual(EXPOSURE_US, GAIN_Q10, 1)
    if rc:
        raise RuntimeError('Set manual profile failed: %d' % rc)
    state = None
    for _ in range(30):
        if cam.read(block_ms=2000) is None:
            raise RuntimeError('Empty image while verifying manual profile')
        state = read_manual(cam, base, sensor_timing)
        if state['verified']:
            return sensor_timing, state
    raise RuntimeError('Manual profile did not reach the sensor: %r' % state)
