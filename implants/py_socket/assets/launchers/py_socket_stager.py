import struct

_MAX = int("$DECLUSOR_MAX_TLV_FRAME_SIZE")

"$DECLUSOR_TRANSPORT_CONNECTOR"

_c = _connect()
try:
    _hdr = _c.read_exact(4)
    if _hdr is None:
        raise EOFError("Stage 1 header EOF")
    _ln = struct.unpack(">I", _hdr)[0]
    if _ln > _MAX:
        raise ValueError("Stage 1 payload exceeds max size")
    _pl = _c.read_exact(_ln)
    if _pl is None:
        raise EOFError("Stage 1 payload EOF")
except BaseException:
    _c.close()
    raise
exec(_pl, {"_chan": _c})
