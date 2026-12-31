"""Attach the independently installed business packages to the running bus.

The durable catalog is the consent record. A stable core registration identifies
the private namespace, not the version of the code. Removing a package detaches
its code and web assets but never removes the core registration or user files.
"""
import base64
from . import business110, locales130, parts140
from .catalog import ROOM
from .errors import require, DeliveryError
from .payload110 import frame

WEB_OWNERS = {path[4:]: mid for mid, paths in business110.PATHS.items()
              for path in paths if path.startswith('web/')}


class Image:
    def __init__(self, record):
        self.version = record['version']
        self.digest = record['digest']
        payload = business110.payload(record)
        self.en = locales130.read(payload[locales130.FILE]) if locales130.FILE in payload else {}
        self.files = {k[4:]: v for k,v in payload.items() if k.startswith('web/')}
        self.frame = frame(base64.b64decode(record['blob'], validate=True))


def target(bus, mid):
    return bus.supervisor.parts[mid] if mid in parts140.IDS else bus.suite.slots[mid]


def asset(bus, name):
    """A payload route can never fall back to loose module sources in a dev tree."""
    slot = target(bus, WEB_OWNERS[name])
    if WEB_OWNERS[name] == parts140.MEMORY and bus.supervisor.available(parts140.MEMORY) and not slot.recorded:
        slot = target(bus, ROOM)
    with slot.lock:
        if slot.status != 'enabled' or slot.image is None:
            return None
        return slot.image.files.get(name)


def _image(entry):
    if not entry or entry['status'] == 'uninstalled':
        return None
    return Image(entry['versions'][entry['current']])


def load(bus):
    try:
        entries = bus.manuals._read()['modules']
    except DeliveryError:
        # A corrupt or missing catalog never authorizes a loose payload.
        bus.install_warning = '无法核验已装模块，已保留数据。请先核对备份。'
        return
    for mid in business110.IDS:
        slot = target(bus,mid)
        entry = entries.get(mid)
        if mid in parts140.IDS:
            slot.recorded = bool(entry)
        try:
            slot.image = _image(entry)
            slot.wanted = entry['status'] if entry else 'uninstalled'
        except (KeyError, ValueError, TypeError):
            slot.image = None
            slot.status = 'failed'
    parts140.compose(bus.supervisor)


def apply(bus, data, mid, save):
    """Serialize module switches with the catalog and only the affected slot.

    Fail closed on a crash between phases. Never automatically register an
    unrecorded payload, auto-enable a disabled grant or clear any business data.
    A failed activation leaves the original version available for rollback.
    """
    entry = data['modules'][mid]
    desired = entry['status']
    slot = target(bus, mid)
    image = _image(entry)
    if mid in parts140.IDS:
        return parts140.apply(bus, data, mid, save, image)
    if desired == 'uninstalled':
        for book in entry['versions'].values():
            book.pop('blob', None)
    with slot.lock:
        require(slot.status not in ('starting','recovering','stopping'), 409, '正在切换模块，请稍后核对。')
        previous = slot.image
        different = previous and image and previous.digest != image.digest
        if (desired != 'enabled' or different or slot.status == 'failed') and slot.status not in ('disabled','uninstalled'):
            slot.control('disable')
        # Persist consent before launching any code. If publishing fails the
        # previous slot is left stopped and its package can be enabled again.
        try:
            save(data)
        except Exception:
            # A commit may already be durable. Match disk, never reactivate
            # anything silently, and offer a retry even when the grant is off.
            try:
                disk=bus.manuals._read()['modules'].get(mid)
                slot.image=_image(disk)
                slot.wanted=disk['status'] if disk else 'uninstalled'
                slot.status='failed' if slot.wanted=='enabled' else slot.wanted
            except Exception:
                slot.status='failed'
            raise
        slot.image = image
        slot.wanted = desired
        if desired != 'enabled':
            slot.status = desired
            return
        if slot.status != 'enabled':
            slot.control('enable')


def control(bus, alias, mid, action):
    require(alias=='star',403,'只有所有者可以启停业务模块。')
    require(mid in business110.IDS and action in ('enable','disable','restart'))
    bus.transit._access(alias, write=True)
    with bus.manuals.lock:
        data=bus.manuals._read()
        entry=data['modules'].get(mid)
        require(entry and entry['status']!='uninstalled',409,'请先选择对应的 .hxwmod 文件安装。')
        if action=='restart':
            require(entry['status']=='enabled',409,'请先启用模块。')
            return target(bus,mid).control('restart')
        entry['status']='enabled' if action=='enable' else 'disabled'
        apply(bus,data,mid,bus.manuals._save)
