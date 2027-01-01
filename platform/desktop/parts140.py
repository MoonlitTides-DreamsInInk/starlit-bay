"""Independent grants for the two views of one versioned private record store.

The store retains its original core registration and serializes record access.
A worker never receives a disabled package. Switches create a new generation,
so no response from the previous combination can cross the transition.
"""
# SPDX-License-Identifier: MPL-2.0
from types import SimpleNamespace
from .catalog import ROOM
from .series122 import split_module
from .errors import require

MEMORY = 'memory'
IDS = (ROOM, MEMORY)


def combined(image):
    return image is not None and not split_module(image.version)


class Part:
    def __init__(self, service, mid):
        self.service, self.mid, self.lock = service, mid, service.lock
        self.image = None
        self.wanted = 'uninstalled'
        self.recorded = False

    @property
    def status(self):
        if self.wanted != 'enabled':
            return self.wanted
        if not self.image:
            return 'failed'
        return self.service.status

    @status.setter
    def status(self, value):
        self.wanted = value

    def control(self, action):
        require(action == 'restart' and self.image and self.wanted == 'enabled', 409)
        self.service.control(action)


def compose(service):
    """Called only at boot or while changing the catalog under the slot lock."""
    archive, memory = (service.parts[mid] for mid in IDS)
    a = archive.image if archive.wanted == 'enabled' else None
    m = memory.image if memory.wanted == 'enabled' else None
    # Old combined packages retain their original functionality until the user
    # explicitly manages Memory. Even an uninstall is a durable opt-out.
    legacy = bool(not memory.recorded and combined(a))
    flags = (1 if a else 0) | (2 if m else 0) | (4 if legacy else 0)
    service.features = frozenset(mid for mid, enabled in ((ROOM, a), (MEMORY, m or legacy)) if enabled)
    if not flags:
        service.image = None
        service.wanted = 'disabled' if archive.image or memory.image else 'uninstalled'
        return
    service.image = SimpleNamespace(
        version=(m or a).version, digest=tuple(x.digest if x else None for x in (a,m)),
        frame=b'SB14'+bytes([flags])+b''.join(x.frame for x in (a,m) if x))
    service.wanted = 'enabled'


def apply(bus, data, mid, save, image):
    service = bus.supervisor
    entry = data['modules'][mid]
    slot = service.parts[mid]
    # A quick install may chain both packages before the first worker is ready.
    # Never wait while holding the slot lock. A replay may need the bus lock.
    if service.status in ('starting','recovering') and service.start_job:
        service.start_job.join(timeout=20)
    with service.lock:
        require(service.status not in ('starting','recovering','stopping'), 409, '模块正在启动，请稍后重试。')
        if entry['status'] == 'uninstalled':
            for book in entry['versions'].values():
                book.pop('blob', None)
        try:
            save(data)
        except Exception:
            # Commit status may be unknown. Old grants must not keep working.
            service.invalidate()
            service.status = 'failed'
            service.features = frozenset()
            service.image = None
            service.wanted = 'failed'
            for part in service.parts.values():
                if part.wanted == 'enabled':
                    part.wanted = 'failed'
            raise
        slot.recorded = True
        slot.wanted, slot.image = entry['status'], image
        old = service.features, getattr(service.image,'digest',None)
        compose(service)
        if service.online and old == (service.features, getattr(service.image,'digest',None)):
            return
        bus.memory = None
        if not service.image:
            if service.revision is not None:
                service.control('disable')
            service.status = service.wanted
            return
        if MEMORY in old[0] and MEMORY not in service.features:
            service.scope_changed()
        service.invalidate()
        # Registration is the common private namespace, never duplicated per view.
        try:
            service.control('enable')
        except Exception:
            service.status = 'failed'
            raise
