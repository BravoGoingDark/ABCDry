"""QA offline guard: loaded automatically when this folder is on PYTHONPATH.

Load, DAST and reliability runs start a local server. Without this guard the
server would forward part of that traffic to Open-Meteo, SoilGrids, Earth
Engine and the tile hosts, i.e. load-test third parties. With it, every
connection to a non-loopback address fails fast, as if the machine were
offline, and the host is appended to $QA_OFFLINE_LOG (one line per attempt)
so the report can list which outbound calls each page makes.
"""
import errno
import ipaddress
import os
import socket

_LOG = os.environ.get('QA_OFFLINE_LOG')
_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex
_real_getaddrinfo = socket.getaddrinfo


def _is_local(host):
    if host is None:
        return True
    host = str(host).strip('[]')
    if host in ('localhost', ''):
        return True
    try:
        ip = ipaddress.ip_address(host.split('%')[0])
    except ValueError:
        return False
    return ip.is_loopback or ip.is_unspecified


def _note(host):
    if _LOG:
        try:
            with open(_LOG, 'a', encoding='utf-8') as fh:
                fh.write(f'{host}\n')
        except OSError:
            pass


def _guarded_getaddrinfo(host, *args, **kwargs):
    if not _is_local(host):
        _note(host)
        raise socket.gaierror(socket.EAI_NONAME, f'QA offline guard: {host} blocked')
    return _real_getaddrinfo(host, *args, **kwargs)


def _guarded_connect(self, address):
    host = address[0] if isinstance(address, tuple) else None
    if self.family in (socket.AF_INET, socket.AF_INET6) and not _is_local(host):
        _note(host)
        raise OSError(errno.ENETUNREACH, f'QA offline guard: {host} blocked')
    return _real_connect(self, address)


def _guarded_connect_ex(self, address):
    host = address[0] if isinstance(address, tuple) else None
    if self.family in (socket.AF_INET, socket.AF_INET6) and not _is_local(host):
        _note(host)
        return errno.ENETUNREACH
    return _real_connect_ex(self, address)


if os.environ.get('QA_OFFLINE', '1') != '0':
    socket.getaddrinfo = _guarded_getaddrinfo
    socket.socket.connect = _guarded_connect
    socket.socket.connect_ex = _guarded_connect_ex
