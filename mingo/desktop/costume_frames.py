"""The native island samples exactly the same dressing sheets as the web UI."""
from functools import lru_cache
from pathlib import Path
import json
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]/'ui/costumes'

@lru_cache(maxsize=1)
def manifest():
    try:
        value=json.loads((ROOT/'manifest.json').read_text())
        if value['size']>0 and value['frames']>1 and value['columns']>0:
            return value
    except (OSError,ValueError,KeyError,TypeError):
        pass
    return {'size':256,'frames':36,'columns':6,'enterMs':1440,'exitMs':960,'roles':[]}

@lru_cache(maxsize=3)
def _sheet(role):
    if role not in manifest()['roles']:
        return None
    try:
        with Image.open(ROOT/f'{role}-sheet.webp') as im:
            return im.convert('RGBA')
    except OSError:
        return None

def frame(role,index):
    image=_sheet(role)
    if image is None:return None
    data=manifest();size=data['size'];cols=data['columns']
    index=max(0,min(data['frames']-1,round(index)))
    x,y=index%cols*size,index//cols*size
    return image.crop((x,y,x+size,y+size))

def plan(source,source_frame,target):
    data=manifest();last=data['frames']-1
    source_frame=max(0,min(last,source_frame)) if source in data['roles'] else 0
    start=source_frame if source==target else 0
    exit_seconds=data['exitMs']/1000*source_frame/last if source!=target else 0
    enter_seconds=data['enterMs']/1000*(1-start/last) if target in data['roles'] else 0
    return {'source':source,'from':source_frame,'target':target,'start':start,'exit':exit_seconds,
            'duration':exit_seconds+enter_seconds}

def pose(change,progress):
    elapsed=max(0,min(1,progress))*change['duration']
    if elapsed<change['exit']:
        return change['source'],change['from']*(1-elapsed/change['exit'])
    if change['target'] in manifest()['roles']:
        duration=change['duration']-change['exit']
        start=change.get('start',0)
        return change['target'],start+(manifest()['frames']-1-start)*min(1,(elapsed-change['exit'])/max(.001,duration))
    return 'idle',0
