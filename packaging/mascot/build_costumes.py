"""Build all ten reusable dressing tracks from the approved raster puppet.

Each sheet starts at the same neutral frame. Playing it backwards undresses;
joining old-out/new-in supports every pair without 110 separate videos.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageSequence
import json, math

ROOT=Path(__file__).resolve().parents[2]
SRC=Path(__file__).with_name('costume_sources')
OUT=ROOT/'mingo/ui/costumes'
SIZE,COUNT,COLS=256,36,6
PARTS={}
SHEETS={
 'base':['body','detective-hat','lens','clean-hat','arm','broom','bucket','grip'],
 'tools':['hardhat','ruler','board','glasses','folders','stethoscope','medical','shield'],
 'services':['delivery-cap','bag','box','ring','disk','helmet','rocket','camera'],
}
for source,names in SHEETS.items():
    im=Image.open(SRC/f'{source}.png').convert('RGBA')
    for i,name in enumerate(names):
        tile=im.crop((round(i%4*im.width/4),round(i//4*im.height/2),round((i%4+1)*im.width/4),round((i//4+1)*im.height/2)))
        bbox=tile.getchannel('A').point(lambda a:255 if a>16 else 0).getbbox()
        PARTS[name]=tile.crop(bbox)

# name, final x/y/width, mode (head/wear/left/right/both), contact fraction.
ROLES={
 'search':[('detective-hat',256,146,210,'head',.12,.76),('lens',365,288,102,'right',.49,.79)],
 'clean':[('clean-hat',256,156,210,'head',.12,.82),('broom',116,355,105,'left',.5,.38),('bucket',386,404,108,'right',.5,.13)],
 'modify':[('hardhat',256,145,192,'head',.12,.85),('ruler',143,334,112,'left',.25,.65),('board',370,325,108,'right',.25,.8)],
 'organize':[('glasses',254,251,158,'wear',.1,.5),('folders',310,349,136,'both',.15,.7)],
 'diagnostic':[('stethoscope',267,352,190,'wear',.08,.3),('medical',131,374,100,'left',.5,.1)],
 'security':[('shield',369,333,118,'right',.15,.6)],
 'transfer':[('delivery-cap',256,151,194,'head',.12,.8),('bag',215,375,175,'wear',.15,.4),('box',371,347,118,'right',.15,.6)],
 'backup':[('ring',256,367,264,'wear',.1,.5),('disk',266,337,142,'both',.15,.7)],
 'performance':[('helmet',256,182,242,'head',.12,.65),('rocket',374,349,116,'right',.3,.7)],
 'screenshot':[('camera',256,341,150,'both',.1,.55)],
}
def ease(v):
    v=max(0,min(1,v));return v*v*(3-2*v)
def mix(a,b,u):return a+(b-a)*u
def sprite(name,x,y,width,angle=0,opacity=1):
    im=PARTS[name];s=width/im.width
    return dict(name=name,p=(x,y),a=(im.width/2,im.height/2),s=(s,s),r=angle,o=opacity)
def point(p,x,y):
    im=PARTS[p['name']];a=math.radians(p['r']);x=(x*im.width-p['a'][0])*p['s'][0];y=(y*im.height-p['a'][1])*p['s'][1]
    return (p['p'][0]+x*math.cos(a)-y*math.sin(a),p['p'][1]+x*math.sin(a)+y*math.cos(a))
def arm(start,end,mirror):
    im=PARTS['arm'];a=(.1*im.width,.08*im.height);dx=.74*im.width;dy=.22*im.height
    tx,ty=end[0]-start[0],end[1]-start[1];sy=-.16 if mirror else .16
    sx=math.sqrt(max(1,tx*tx+ty*ty-(dy*sy)**2))/dx
    r=math.degrees(math.atan2(ty,tx)-math.atan2(dy*sy,dx*sx))
    return dict(name='arm',p=start,a=a,s=(sx,sy),r=r,o=1)
def pose(role,t):
    body=sprite('body',256,307+3*math.sin(t*math.pi*2),320)
    if t==0:return [sprite('body',256,307,320)]
    left,right=(151,344),(361,344);items=[];has_head=any(p[4]=='head' for p in ROLES[role]);head_done=.66
    for i,(name,x,y,w,mode,hx,hy) in enumerate(ROLES[role]):
        if mode=='head':
            u=ease((t-.04)/.58)
            # Up the side, then onto the head; never pass across the eyes.
            if u<.55:
                v=u/.55;px,py=mix(142,140,v),mix(385,112,v)
            else:
                v=(u-.55)/.45;px,py=mix(140,x,v),mix(112,y,v)
            p=sprite(name,px,py,w,-20*(1-u),ease((t-.02)/.12));hand=point(p,hx,hy)
            if t<head_done:left=hand
            elif t<.8:
                v=ease((t-head_done)/.14);left=(mix(hand[0],151,v),mix(hand[1],344,v))
        else:
            start=.52 if has_head else .08
            u=ease((t-start)/(.4 if has_head else .72))
            px=mix(x+(-35 if mode=='left' else 35 if mode=='right' else 0),x,u)
            py=mix(min(420,y+100),y,u)
            p=sprite(name,px,py,w,(-12 if mode=='left' else 12)*(1-u),ease((t-start)/.12))
            hand=point(p,hx,hy)
            if p['o']>0:
                if mode=='left':left=hand
                elif mode=='right':right=hand
                elif mode=='both':left=hand;right=point(p,1-hx,hy)
                elif not has_head and t<.82:
                    v=ease((t-.7)/.12);left=(mix(hand[0],151,v),mix(hand[1],344,v))
        items.append(p)
    visibility=ease(t/.12)
    arms=[arm((166,302),left,True),arm((346,302),right,False),sprite('grip',*left,32,-18),sprite('grip',*right,32,162)]
    for p in arms:p['o']*=visibility
    return [body,*arms[:2],*items,*arms[2:]]

def render(parts):
    out=Image.new('RGBA',(SIZE,SIZE));k=SIZE/512
    for p in parts:
        if p['o']<=0:continue
        im=PARTS[p['name']];sx,sy=(v*k for v in p['s']);px,py=(v*k for v in p['p']);ax,ay=p['a'];a=math.radians(p['r']);c,s=math.cos(a),math.sin(a)
        inv=(c/sx,s/sx,ax-(c*px+s*py)/sx,-s/sy,c/sy,ay+(s*px-c*py)/sy)
        layer=im.transform((SIZE,SIZE),Image.Transform.AFFINE,inv,Image.Resampling.BICUBIC)
        if p['o']<1:layer.putalpha(layer.getchannel('A').point(lambda a:round(a*p['o'])))
        out.alpha_composite(layer)
    return out

def build_gesture():
    # Keep the existing listening gesture in the same character box as the
    # dressing tracks. One fixed transform preserves all original movement.
    target=Image.open(OUT/'idle.webp').getchannel('A').getbbox()
    video=Image.open(ROOT/'mingo/ui/mingo-explain.webp')
    reference=video.convert('RGBA').getchannel('A').getbbox()
    scale=min((target[2]-target[0])/(reference[2]-reference[0]),
              (target[3]-target[1])/(reference[3]-reference[1]))
    dx=(target[0]+target[2])/2-scale*(reference[0]+reference[2])/2
    dy=target[3]-scale*reference[3]
    frames=[];durations=[]
    for frame in ImageSequence.Iterator(video):
        rgba=frame.convert('RGBA')
        durations.append(frame.info.get('duration',120))
        frames.append(rgba.transform((SIZE,SIZE),Image.Transform.AFFINE,
            (1/scale,0,-dx/scale,0,1/scale,-dy/scale),Image.Resampling.BICUBIC))
    frames[0].save(OUT/'explain.webp',save_all=True,append_images=frames[1:],
                   duration=durations,loop=0,lossless=True,method=1)

def build():
    OUT.mkdir(exist_ok=True)
    idle=render(pose('search',0));idle.save(OUT/'idle.webp',lossless=True,method=3)
    contact=Image.new('RGB',(1280,560),'#e7e1e4');draw=ImageDraw.Draw(contact)
    for n,role in enumerate(ROLES):
        frames=[render(pose(role,i/(COUNT-1))) for i in range(COUNT)]
        assert frames[0].tobytes()==idle.tobytes()
        sheet=Image.new('RGBA',(SIZE*COLS,SIZE*COLS))
        for i,frame in enumerate(frames):sheet.paste(frame,(i%COLS*SIZE,i//COLS*SIZE))
        sheet.save(OUT/f'{role}-sheet.webp',lossless=True,method=1)
        frames[-1].save(OUT/f'{role}.webp',lossless=True,method=3)
        x=n%5*256;y=n//5*280;contact.paste(frames[-1],(x,y),frames[-1]);draw.text((x+10,y+258),role,fill='black')
        print(role,(OUT/f'{role}-sheet.webp').stat().st_size,flush=True)
    config=dict(version=1,size=SIZE,columns=COLS,frames=COUNT,enterMs=1440,exitMs=960,roles=list(ROLES))
    (OUT/'manifest.json').write_text(json.dumps(config,indent=2))
    (OUT/'manifest.js').write_text('window.MINGO_COSTUMES='+json.dumps(config)+';\n')
    preview=ROOT/'ui-preview';preview.mkdir(exist_ok=True);contact.save(preview/'all-costumes.png')
    # Gaze stays live in the island, in the same proportional box as the body.
    old=Image.open(ROOT/'mingo/ui/mingo-gaze.png').convert('RGBA');cell=old.width//5
    grid=Image.new('RGBA',old.size)
    for row in range(5):
        for col in range(5):
            face=old.crop((col*cell,row*cell,(col+1)*cell,(row+1)*cell))
            face.thumbnail((round(cell*.66),round(cell*.72)),Image.Resampling.LANCZOS)
            grid.alpha_composite(face,(col*cell+(cell-face.width)//2,row*cell+round(cell*.26)))
    grid.save(OUT/'gaze.png')
    build_gesture()
if __name__=='__main__':build()
