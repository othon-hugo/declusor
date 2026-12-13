import hashlib
import hmac
import os
import socket
import struct

_MAX = int("$DECLUSOR_MAX_TLV_FRAME_SIZE")

def _re(s, n):
    b = bytearray()
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            return None
        b.extend(c)
    return bytes(b)

class _RawChannel:
    def __init__(self, s):
        self._s = s
    def read_exact(self, n):
        return _re(self._s, n)
    def write(self, d):
        if d:
            self._s.sendall(d)
    def close(self):
        self._s.close()

class _XorChannel:
    def __init__(self, s, k):
        if not k:
            raise ValueError("XOR key cannot be empty")
        self._s = s
        self._k = k
        self._r = 0
        self._w = 0
    def _x(self, d, o):
        kl = len(self._k)
        return bytes(b ^ self._k[(o + i) % kl] for i, b in enumerate(d))
    def read_exact(self, n):
        d = _re(self._s, n)
        if d is None:
            return None
        out = self._x(d, self._r)
        self._r = (self._r + len(d)) % len(self._k)
        return out
    def write(self, d):
        if d:
            self._s.sendall(self._x(d, self._w))
            self._w = (self._w + len(d)) % len(self._k)
    def close(self):
        self._s.close()

class _HmacChannel:
    _FH = struct.Struct(">8sQI")
    def __init__(self, s, k):
        if not k:
            raise ValueError("HMAC key cannot be empty")
        self._s = s
        self._k = k
        self._sc = 0
        self._rc = 0
        self._buf = bytearray()
    def _t(self, lbl, *ps):
        h = hmac.new(self._k, digestmod=hashlib.sha256)
        h.update(lbl)
        for p in ps:
            h.update(p)
        return h.digest()
    def establish(self):
        hi = _re(self._s, 42)
        if not hi or hi[:10] != b"DECLHMAC1I":
            raise ValueError("Invalid HMAC initiator")
        rn = os.urandom(32)
        tr = hi[10:] + rn
        self._s.sendall(b"DECLHMAC1R" + rn + self._t(b"response", tr))
        pf = _re(self._s, 42)
        if pf != b"DECLHMAC1P" + self._t(b"proof", tr):
            raise ValueError("Invalid HMAC proof")
        self._s.sendall(b"DECLHMAC1A" + self._t(b"ack", tr))
    def read_exact(self, n):
        while len(self._buf) < n:
            hd = _re(self._s, 20)
            if hd is None:
                return None
            mg, ct, ln = self._FH.unpack(hd)
            if mg != b"DHMACFR1" or ct != self._rc or ln > _MAX:
                raise ValueError("Invalid HMAC frame")
            pl = _re(self._s, ln)
            tg = _re(self._s, 32)
            if pl is None or tg is None or not hmac.compare_digest(tg, self._t(b"initiator-frame", hd, pl)):
                raise ValueError("HMAC auth failed")
            self._rc += 1
            self._buf.extend(pl)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out
    def write(self, d):
        if d:
            if len(d) > _MAX:
                raise ValueError("HMAC frame exceeds max size")
            hd = self._FH.pack(b"DHMACFR1", self._sc, len(d))
            self._s.sendall(hd + d + self._t(b"responder-frame", hd, d))
            self._sc += 1
    def close(self):
        self._s.close()

_s = socket.create_connection(("$DECLUSOR_HOST", int("$DECLUSOR_PORT")))
_c = None
try:
    _tl = "$DECLUSOR_TRANSPORT"
    _tk = bytes.fromhex("$DECLUSOR_TRANSPORT_KEY")
    if _tl == "xor":
        _c = _XorChannel(_s, _tk)
    elif _tl == "hmac":
        _c = _HmacChannel(_s, _tk)
        _c.establish()
    else:
        _c = _RawChannel(_s)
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
    if _c is not None:
        _c.close()
    else:
        _s.close()
    raise
exec(_pl, {"_chan": _c})
