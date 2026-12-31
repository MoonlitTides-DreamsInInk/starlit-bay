"""The base owns the first-party interface contract. No imports from payload modules."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
ARCHIVE=dict(id='archive-room',version='0.2.0',api=1,capabilities=['identity','private.access'])
ROOM=ARCHIVE['id']
SIDES={name:dict(id=name,version='0.1.0',api=1,capabilities=['identity','private.access'])
       for name in ('exchange','collaboration')}
# Stored module contract, independent of the desktop release. Keep the approved revision.
SIDES['exchange']['version']='0.20.0'
HUB_WEB={'desktop/accounts18.js':'text/javascript','desktop/accounts18.css':'text/css','social17.js':'text/javascript','social17.css':'text/css','desktop/native15.js':'text/javascript','desktop/native15.css':'text/css','desktop/resident.css':'text/css','desktop/resident.js':'text/javascript','desktop/inbox.js':'text/javascript','desktop/inbox.css':'text/css','desktop/link.js':'text/javascript','desktop/link.css':'text/css','desktop/notices.js':'text/javascript','desktop/notices.css':'text/css',
         'hub.html':'text/html','desktop/crew.js':'text/javascript','desktop/crew.css':'text/css',
         **{name+'.'+suffix:kind for name in ('hub',*SIDES)
            for suffix,kind in (('css','text/css'),('js','text/javascript'))}}
SLOTS=((ROOM,'档案室',ARCHIVE),('exchange','交流',None),('collaboration','协作',None),('memory','记忆库',None))
WEB={
 'index.html':'text/html','mark.svg':'image/svg+xml','lake.png':'image/png',
 **{name+'.'+suffix:kind for name in ('room','profiles','folders','library','memory','organize11','desktop/modules')
    for suffix,kind in (('css','text/css'),('js','text/javascript'))}
}
BASE_WEB={'base/lang130.js':'text/javascript','base/welcome130.js':'text/javascript',
          'base/welcome130.css':'text/css','desktop/help14.js':'text/javascript','desktop/help14.css':'text/css','base/window.js':'text/javascript','base/window.css':'text/css','base/index.html':'text/html','base/base.js':'text/javascript','base/base.css':'text/css',
          'base/transit.css':'text/css','base/transit.js':'text/javascript'}
def view(status,pending=0,held=0):
    active=ROOM if status=='enabled' else ''
    return dict(api=1,active=active,synthetic=True,pending=pending,held=held,modules=[
        dict(id=key,label=label,status=status if key==ROOM else 'uninstalled',
             version=manifest['version'] if manifest and status not in ('uninstalled','unavailable') else '')
        for key,label,manifest in SLOTS])
