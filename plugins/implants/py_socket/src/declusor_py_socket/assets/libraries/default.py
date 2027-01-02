"""Standard runtime helper library for remote Python sessions.

Provides an Anti-Corruption Layer (ACL) of multi-fallback primitives for
encoding, compression, hashing, archiving, storage, remote execution,
network requests, system inspection, and presentation without external
dependencies. Compatible with Python 3.6+.
"""

import base64
import binascii
import gzip
import hashlib
import inspect
import io
import marshal
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import zlib
from contextlib import suppress
from typing import IO, Any, Callable, Dict, List, Optional, Sequence, Union

try:
    import grp
    import pwd
except ImportError:  # Windows / minimal builds
    grp = None  # type: ignore[assignment]
    pwd = None  # type: ignore[assignment]

# --- Communication & Stream Channels ---

CH_STDOUT: int = 1
STREAM_CHUNK_SIZE: int = 4096
PRIVATE_EXEC_MODE: int = 0o700

_PRUNE_PATHS = frozenset({"/proc", "/sys", "/dev", "/run", "/snap", "/var/run"})


# --- Capability Discovery ---


def have(command: str) -> bool:
    """Return whether an executable command is available in PATH."""

    return shutil.which(command) is not None


# --- Encoding, Compression & Cryptographic Hashing ---


def _to_bytes(data: Union[str, bytes]) -> bytes:
    """Coerce string or bytes input to raw bytes."""

    if isinstance(data, str):
        return data.encode("utf-8")
    return bytes(data)


def hash_value(data: Union[str, bytes], algo: str = "sha256") -> str:
    """Calculate the hexadecimal cryptographic digest of input data."""

    raw = _to_bytes(data)

    with suppress(ValueError, TypeError):
        h = hashlib.new(algo)
        h.update(raw)
        return h.hexdigest()

    return hashlib.sha256(raw).hexdigest()


def decode_base64(data: Union[str, bytes]) -> bytes:
    """Decode Base64 input into raw bytes, returning empty bytes on invalid input."""

    if not data:
        return b""

    with suppress(ValueError, binascii.Error, TypeError):
        return base64.b64decode(data)

    return b""


def encode_base64(data: Union[str, bytes]) -> str:
    """Encode raw bytes or string into an ASCII Base64 string."""

    raw = _to_bytes(data)

    with suppress(TypeError, ValueError):
        return base64.b64encode(raw).decode("ascii")

    return ""


encode_b64 = encode_base64
decode_b64 = decode_base64


def compress_gzip(data: Union[str, bytes]) -> bytes:
    """Compress raw bytes or string using gzip format."""

    raw = _to_bytes(data)

    with suppress(OSError, ValueError, TypeError):
        return gzip.compress(raw)

    return b""


def decompress_gzip(data: bytes) -> bytes:
    """Decompress gzip-formatted bytes into raw bytes."""

    if not data:
        return b""

    with suppress(OSError, zlib.error, EOFError, ValueError):
        return gzip.decompress(data)

    return b""


# --- File Storage, Archiving & Artifact Cleanup ---


def _resolve_writable_dir() -> str:
    """Resolve a writable ephemeral directory on the target host."""

    candidates = [
        tempfile.gettempdir(),
        "/dev/shm",
        "/tmp",
        "/var/tmp",
        os.getcwd(),
    ]
    for candidate in candidates:
        if candidate and os.path.isdir(candidate) and os.access(candidate, os.W_OK):
            return candidate
    return tempfile.gettempdir()


def store_file(data: bytes, target_path: str = "") -> str:
    """Write raw bytes to a target file or ephemeral location with mode 0600 and return its path."""

    created_temp = ""

    try:
        if not target_path:
            fd, created_temp = tempfile.mkstemp(prefix=".declusor_", dir=_resolve_writable_dir())
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            return created_temp

        if os.path.islink(target_path):
            raise OSError("Refusing to write through symlink: {}".format(target_path))

        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(target_path, flags, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        with suppress(OSError):
            os.chmod(target_path, 0o600)
        return target_path
    except OSError as exc:
        if created_temp:
            with suppress(OSError):
                os.remove(created_temp)
        print("[py_socket error] {}: {}".format(type(exc).__name__, exc), file=sys.stderr)
        return ""


def read_file(target_path: str, max_bytes: int = 67108864) -> None:
    """Read a bounded target file and print a framed Base64 envelope ('OK:<b64>' or 'ERR:<reason>')."""

    if not target_path:
        print("ERR:file path cannot be empty")
        return

    if not os.path.exists(target_path):
        print("ERR:file does not exist: {}".format(target_path))
        return

    if not os.path.isfile(target_path):
        print("ERR:path is not a regular file: {}".format(target_path))
        return

    try:
        with open(target_path, "rb") as fh:
            data = fh.read(max_bytes + 1)
    except OSError as exc:
        print("ERR:{}".format(exc))
        return

    if len(data) > max_bytes:
        print("ERR:file exceeds maximum size limit ({} bytes)".format(max_bytes))
        return

    print("OK:{}".format(encode_base64(data)))


def remove_file(target_path: str) -> None:
    """Silently remove a target file or directory path."""

    if not target_path:
        return

    with suppress(OSError):
        if os.path.isdir(target_path) and not os.path.islink(target_path):
            shutil.rmtree(target_path, ignore_errors=True)
        else:
            os.remove(target_path)


def archive_dir(source_dir: str, target_path: str = "") -> Union[bytes, str]:
    """Package a directory into a compressed tar.gz archive in memory or on disk."""

    if not os.path.isdir(source_dir):
        return "" if target_path else b""

    with suppress(tarfile.TarError, OSError):
        if target_path:
            with tarfile.open(target_path, "w:gz") as tar:
                tar.add(source_dir, arcname=".")

            return target_path

        buf = io.BytesIO()

        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            tar.add(source_dir, arcname=".")

        return buf.getvalue()

    return "" if target_path else b""


def _extract_tar_safely(tar: tarfile.TarFile, dest_dir: str) -> None:
    """Extract tarfile safely using data filter on Python 3.12+ or manual validation on 3.6-3.11."""

    if "filter" in inspect.signature(tar.extractall).parameters:
        tar.extractall(dest_dir, filter="data")  # type: ignore[call-arg]
        return

    real_root = os.path.realpath(dest_dir)
    root_prefix = real_root + os.sep

    for member in tar.getmembers():
        if member.isdev() or member.isfifo():
            raise ValueError("Unsafe device or FIFO archive member: {}".format(member.name))

        norm_parts = member.name.replace("\\", "/").split("/")
        if os.path.isabs(member.name) or ".." in norm_parts:
            raise ValueError("Archive member escapes destination directory: {}".format(member.name))

        target_path = os.path.realpath(os.path.join(real_root, member.name))

        if target_path != real_root and not target_path.startswith(root_prefix):
            raise ValueError("Archive member escapes destination directory: {}".format(member.name))

        if member.issym() or member.islnk():
            link_base = os.path.dirname(target_path) if member.issym() else real_root
            link_target = os.path.realpath(os.path.join(link_base, member.linkname))

            if link_target != real_root and not link_target.startswith(root_prefix):
                raise ValueError("Archive link escapes destination directory: {}".format(member.name))

        tar.extract(member, real_root)


def extract_archive(source: Union[bytes, str], dest_dir: str = ".") -> str:
    """Extract a compressed tar.gz archive from raw bytes or file path into a directory."""

    with suppress(tarfile.TarError, OSError, ValueError):
        os.makedirs(dest_dir, exist_ok=True)

        if isinstance(source, bytes):
            with tarfile.open(fileobj=io.BytesIO(source), mode="r:gz") as tar:
                _extract_tar_safely(tar, dest_dir)
            return dest_dir

        if isinstance(source, str):
            if not os.path.isfile(source):
                return ""

            with tarfile.open(source, mode="r:gz") as tar:
                _extract_tar_safely(tar, dest_dir)
            return dest_dir

    return ""


# --- Network Transfer Primitives ---


def fetch_url(
    url: str,
    target_path: str = "",
    headers: Optional[Dict[str, str]] = None,
    method: str = "GET",
    timeout: float = 5,
) -> Union[bytes, str]:
    """Retrieve remote content over HTTP/HTTPS into memory or a local file."""

    with suppress(urllib.error.URLError, OSError, ValueError):
        req = urllib.request.Request(url, headers=headers or {}, method=method)

        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload: bytes = resp.read()

            if target_path:
                return store_file(payload, target_path)

            return payload

    return "" if target_path else b""


# --- Remote Execution & Subprocess Orchestration ---


def run_command(command: Union[str, Sequence[str]], timeout: int = 10, require_zero_exit: bool = False) -> str:
    """Execute a system command and return stripped stdout, or empty string on failure.

    Strings execute via the system shell (``shell=True``). Sequences execute directly
    as argument vectors without shell interpolation (``shell=False``).
    """

    use_shell = isinstance(command, str)
    cmd_arg: Union[str, List[str]] = command if isinstance(command, str) else list(command)

    if not cmd_arg:
        return ""

    with suppress(OSError, subprocess.SubprocessError, ValueError):
        res = subprocess.run(
            cmd_arg,
            shell=use_shell,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            universal_newlines=True,
            timeout=timeout,
            check=False,
        )
        if res.stdout and (not require_zero_exit or res.returncode == 0):
            return res.stdout.strip()

    return ""


def run_command_fallbacks(
    commands: Sequence[Union[str, Sequence[str]]],
    timeout: int = 10,
    require_zero_exit: bool = False,
) -> str:
    """Try candidate commands in order and return the first non-empty stdout."""

    for cmd in commands:
        output = run_command(cmd, timeout=timeout, require_zero_exit=require_zero_exit)
        if output:
            return output

    return ""


def execute_source(
    code: str,
    filename: str = "<remote_payload>",
    scope: Optional[Dict[str, Any]] = None,
    argv: Optional[Sequence[str]] = None,
) -> None:
    """Compile and evaluate Python source code within the target namespace."""

    old_argv: Optional[List[str]] = None
    if argv is not None:
        old_argv = sys.argv
        sys.argv = list(argv)

    try:
        compiled = compile(code, filename, "exec")
        exec(compiled, scope if scope is not None else globals())
    except (Exception, SystemExit) as exc:
        print("[py_socket error] {}: {}".format(type(exc).__name__, exc), file=sys.stderr)
    finally:
        if old_argv is not None:
            sys.argv = old_argv


def execute_bytecode(data: bytes, scope: Optional[Dict[str, Any]] = None) -> None:
    """Unmarshal and execute compiled bytecode within the target namespace."""

    try:
        code_obj = marshal.loads(data)
        exec(code_obj, scope if scope is not None else globals())
    except (Exception, SystemExit) as exc:
        print("[py_socket error] {}: {}".format(type(exc).__name__, exc), file=sys.stderr)


def _stream_process_output(proc: "subprocess.Popen[bytes]", output_buffer: Optional[IO[bytes]] = None) -> None:
    """Read subprocess stdout chunks and forward them to the active output sink."""

    send_fn = globals().get("_send_frame")

    try:
        while proc.stdout is not None:
            read_fn = getattr(proc.stdout, "read1", proc.stdout.read)
            chunk = read_fn(STREAM_CHUNK_SIZE)
            if not chunk:
                break

            if output_buffer is not None:
                output_buffer.write(chunk)
            elif send_fn:
                send_fn(CH_STDOUT, chunk)
            else:
                sys.stdout.buffer.write(chunk)
                sys.stdout.buffer.flush()
    finally:
        if proc.stdout is not None:
            proc.stdout.close()
        if proc.poll() is None:
            with suppress(OSError):
                proc.kill()
        proc.wait()


def execute_binary(filepath: str, *args: str, cleanup: bool = False) -> None:
    """Set executable permissions, run a binary subprocess, and stream output."""

    try:
        try:
            with suppress(OSError):
                os.chmod(filepath, PRIVATE_EXEC_MODE)

            proc = subprocess.Popen([filepath, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        except OSError as exc:
            print("[py_socket error] {}: {}".format(type(exc).__name__, exc), file=sys.stderr)
            return

        _stream_process_output(proc)
    finally:
        if cleanup:
            remove_file(filepath)


def execute_system_command(command: str, output_buffer: Optional[IO[bytes]] = None) -> None:
    """Execute a shell command and stream output to a buffer or active transport channel."""

    try:
        proc = subprocess.Popen(command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as exc:
        print("[py_socket error] {}: {}".format(type(exc).__name__, exc), file=sys.stderr)
        return

    _stream_process_output(proc, output_buffer=output_buffer)


# --- Presentation & Output Formatting ---


def label(title: str, content: str = "") -> None:
    """Print an uppercase underlined section header and optional content."""

    heading = title.upper()
    separator = "-" * len(heading)

    print("\n{}\n{}".format(heading, separator))

    if content:
        print(content)


def format_table(headers: List[str], rows: List[List[str]]) -> str:
    """Format headers and tabular string rows into an aligned plain-text table."""

    if not headers:
        return ""

    all_rows = [headers] + [list(row) for row in rows]
    col_widths = [max(len(str(row[i])) for row in all_rows if i < len(row)) for i in range(len(headers))]

    lines = []

    for row in all_rows:
        cells = (str(row[i]).ljust(col_widths[i]) if i < len(row) else "".ljust(col_widths[i]) for i in range(len(headers)))
        lines.append("  ".join(cells).rstrip())

    return "\n".join(lines)


# --- System, Process, Socket & Filesystem Inspection ---


def is_writable_file(path: str) -> bool:
    """Return whether ``path`` is a regular file writable by the current user or world."""

    try:
        st = os.lstat(path)
    except OSError:
        return False

    if not stat.S_ISREG(st.st_mode):
        return False

    return os.access(path, os.W_OK) or bool(st.st_mode & stat.S_IWOTH)


def get_current_user() -> str:
    """Resolve the current effective username via a multi-tier fallback chain."""

    if pwd is not None and hasattr(os, "geteuid"):
        with suppress(KeyError):
            return pwd.getpwuid(os.geteuid()).pw_name

    for cmd in (["id", "-un"], ["whoami"]):
        user = run_command(cmd)
        if user:
            return user

    for env_key in ("USER", "LOGNAME", "USERNAME"):
        val = os.environ.get(env_key, "").strip()
        if val:
            return val

    if hasattr(os, "geteuid"):
        return str(os.geteuid())

    return "unknown"


CURRENT_USER: str = get_current_user()


def run_safe_find(
    root: str = "/",
    maxdepth: Optional[int] = None,
    predicate: Optional[Callable[[str], bool]] = None,
) -> List[str]:
    """Walk ``root`` while pruning volatile pseudo-filesystems, returning matching paths."""

    if not root:
        return []

    clean_root = os.path.normpath(root)
    if clean_root.startswith("//"):
        clean_root = "/" + clean_root.lstrip("/")
    if not os.path.exists(clean_root):
        return []

    if maxdepth is not None and maxdepth <= 0:
        if predicate is None or predicate(clean_root):
            return [clean_root]
        return []

    results: List[str] = []
    base_depth = 0 if clean_root == "/" else clean_root.count(os.sep)

    for dirpath, dirnames, filenames in os.walk(clean_root, followlinks=False):
        norm_dir = "/" if dirpath == "/" else dirpath.rstrip("/")
        if norm_dir in _PRUNE_PATHS:
            dirnames[:] = []
            continue

        dirnames[:] = [
            d for d in sorted(dirnames) if (os.path.join(norm_dir, d) if norm_dir != "/" else "/" + d) not in _PRUNE_PATHS
        ]

        child_dirs = list(dirnames)
        child_files = sorted(filenames)
        cur_depth = 0 if norm_dir == "/" else norm_dir.count(os.sep) - base_depth

        if maxdepth is not None and (cur_depth + 1) >= maxdepth:
            dirnames[:] = []

        for entry in child_dirs + child_files:
            full_path = os.path.join(norm_dir, entry) if norm_dir != "/" else "/" + entry
            if predicate is None or predicate(full_path):
                results.append(full_path)

    return results


def list_processes() -> str:
    """List running processes with full command-line arguments."""

    output = run_command_fallbacks(
        [
            ["ps", "-eo", "user,pid,stime,args"],
            ["ps", "aux"],
            ["ps", "-ef"],
        ]
    )
    if output:
        return output

    if not os.path.isdir("/proc"):
        return ""

    lines: List[str] = []
    for entry in sorted(os.listdir("/proc")):
        if not entry.isdigit():
            continue
        cmdline_path = os.path.join("/proc", entry, "cmdline")
        with suppress(OSError):
            with open(cmdline_path, "rb") as fh:
                raw_cmd = fh.read().replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()
            if raw_cmd:
                lines.append("{} {}".format(entry, raw_cmd))

    return "\n".join(lines)


def list_sockets(mode: str = "listening") -> str:
    """List network sockets by state ('listening' or 'established')."""

    if mode == "established":
        output = run_command_fallbacks(
            [
                ["ss", "-antup"],
                ["netstat", "-antup"],
                ["lsof", "-i", "-n", "-P"],
            ]
        )
        if not output:
            return ""
        return "\n".join(line for line in output.splitlines() if "ESTABLISHED" in line)

    output = run_command_fallbacks(
        [
            ["ss", "-tunlp"],
            ["netstat", "-tunlp"],
        ]
    )
    if output:
        return output

    lsof_out = run_command(["lsof", "-i", "-n", "-P"])
    if not lsof_out:
        return ""
    return "\n".join(line for line in lsof_out.splitlines() if "LISTEN" in line)


def _format_stat_entry(path: str, delimiter: str = " ") -> str:
    """Format permissions, owner:group, and path for a single filesystem entry."""

    st = os.lstat(path)
    mode_str = stat.filemode(st.st_mode)
    owner = str(st.st_uid)
    group = str(st.st_gid)

    if pwd is not None:
        with suppress(KeyError):
            owner = pwd.getpwuid(st.st_uid).pw_name
    if grp is not None:
        with suppress(KeyError):
            group = grp.getgrgid(st.st_gid).gr_name

    if delimiter == ";":
        return "{};{}:{};{}".format(mode_str, owner, group, path)
    return "{:<12} {}:{:<10} {}".format(mode_str, owner, group, path)


def list_perms(target: str = ".") -> str:
    """Inspect permissions and ownership of directory entries."""

    if not os.path.exists(target):
        return ""

    entries: List[str] = [target]
    if os.path.isdir(target):
        with suppress(OSError):
            for name in sorted(os.listdir(target)):
                entries.append(os.path.join(target, name))

    lines: List[str] = []
    for entry in entries:
        with suppress(OSError):
            lines.append(_format_stat_entry(entry, delimiter=" "))

    return "\n".join(lines)


def format_perms(paths: Sequence[str]) -> str:
    """Format file paths into semicolon-delimited 'Permissions;Owner:Group;Path' lines."""

    lines: List[str] = []
    for path in paths:
        if not path:
            continue
        with suppress(OSError):
            lines.append(_format_stat_entry(path, delimiter=";"))

    return "\n".join(lines)


def format_perms_table(paths: Sequence[str]) -> str:
    """Format file paths into column-aligned permission rows matching ``format_perms | column -t -s ';'``."""

    raw = format_perms(paths)
    if not raw:
        return ""

    rows = [line.split(";", 2) for line in raw.splitlines()]
    col_widths = [max(len(row[i]) for row in rows if i < len(row)) for i in range(3)]
    return "\n".join(
        "  ".join(row[i].ljust(col_widths[i]) if i < len(row) else "".ljust(col_widths[i]) for i in range(3)).rstrip()
        for row in rows
    )


def get_system_summary() -> Dict[str, Union[str, int]]:
    """Collect core operating environment, platform, identity, and process attributes."""

    return {
        "platform": platform.system(),
        "architecture": platform.machine(),
        "release": platform.release(),
        "python_version": sys.version.split()[0],
        "username": get_current_user(),
        "pid": os.getpid(),
    }
