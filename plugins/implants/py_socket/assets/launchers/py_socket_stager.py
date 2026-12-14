import struct as s

_MAX = int("$DECLUSOR_MAX_TLV_FRAME_SIZE")

"$DECLUSOR_TRANSPORT_CONNECTOR"

_c = _connect()
try:
    _hdr = _c.read_exact(4)
    if _hdr is None:
        raise EOFError
    _ln = s.unpack(">I", _hdr)[0]
    if _ln > _MAX:
        raise ValueError
    _pl = _c.read_exact(_ln)
    if _pl is None:
        raise EOFError
except BaseException:
    _c.close()
    raise
exec(_pl, {"_chan": _c})
