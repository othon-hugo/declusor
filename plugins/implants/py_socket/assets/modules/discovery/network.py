# -----------------------------------------------------------------------------
# Enumerates host network topology, interfaces, routing, and active socket
# states.
# -----------------------------------------------------------------------------

import os
from contextlib import suppress
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from default import have, label, list_sockets, run_command, run_command_fallbacks

# Network Interfaces & Addresses
iface_out = ""
if have("ip"):
    iface_out = run_command(["ip", "-br", "addr"]) or run_command(["ip", "addr"])
elif have("ifconfig"):
    iface_out = run_command(["ifconfig", "-a"])

if iface_out:
    label("Network Interfaces & Addresses", iface_out)

# DNS Resolvers
if os.path.isfile("/etc/resolv.conf"):
    with suppress(OSError):
        with open("/etc/resolv.conf", encoding="utf-8", errors="replace") as fh:
            ns_lines = [
                line.rstrip("\r\n")
                for line in fh
                if line.strip() and not line.lstrip().startswith(("#", ";")) and "nameserver" in line
            ]
        if ns_lines:
            label("DNS Nameservers", "\n".join(ns_lines))

# Local Host Mappings
if os.path.isfile("/etc/hosts"):
    with suppress(OSError):
        with open("/etc/hosts", encoding="utf-8", errors="replace") as fh:
            host_lines: List[str] = [
                line.rstrip("\r\n") for line in fh if line.strip() and not line.lstrip().startswith("#")
            ]
        if host_lines:
            label("Host Mappings (/etc/hosts)", "\n".join(host_lines))

# Neighbor / ARP Cache
arp_out = run_command_fallbacks([["ip", "neighbour"], ["arp", "-a"]])
if arp_out:
    label("ARP & Neighbor Cache", arp_out)

# Routing Table
route_out = run_command_fallbacks([["ip", "route"], ["route", "-n"], ["netstat", "-rn"]])
if route_out:
    label("Routing Table", route_out)

# Listening Sockets
listening_out = list_sockets("listening")
if listening_out:
    label("Listening Services", listening_out)

# Active Established Connections
established_out = list_sockets("established")
if established_out:
    label("Active Connections", established_out)
