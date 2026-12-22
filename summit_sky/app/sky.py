"""Summit night panel. Render on the host. The device only needs rows of ink.

From the Stargazer's Summit design kit v3.5 (Sky/sky.py). Add-on changes: the
time zone (SKY_TZ), the Inter Bold path (INTER_BOLD) and the title stamp
location have defaults, so the server can import it.
"""
from pathlib import Path
from functools import lru_cache
from math import *
from zoneinfo import ZoneInfo
from datetime import datetime, timedelta, timezone
import json,os
import events as sky_events
import astronomy as ax
import ephem
from PIL import Image,ImageDraw,ImageFont,ImageChops

HERE=Path(__file__).resolve().parent
ZONE=ZoneInfo(os.getenv("SKY_TZ") or "America/New_York")
UTC=timezone.utc
STARS=json.loads((HERE/'hipparcos.json').read_text())
LINES=json.loads((HERE/'lines.json').read_text())
PLANETS=['Mercury','Venus','Mars','Jupiter','Saturn']
CX,CY,R=310,476,233
DECK=float(os.getenv("DECK_AZ","337.5"))%360
def relative(az):
 diff=(az-DECK+180)%360-180
 side='right' if diff>0 else 'left'
 if abs(diff)<17:return 'Straight ahead'
 if abs(diff)<65:return 'Ahead '+side
 if abs(diff)<104:return 'To your '+side
 if abs(diff)<157:return 'Behind '+side
 return 'Behind you'
def rotate(az):return (az-DECK+180)%360
def observer():return ax.Observer(float(os.environ['SUMMIT_LAT']),float(os.environ['SUMMIT_LON']),0)
def at(t):
 t=t.astimezone(UTC)
 return ax.Time.Make(t.year,t.month,t.day,t.hour,t.minute,t.second+t.microsecond/1e6)
def local(t):return t.Utc().replace(tzinfo=UTC).astimezone(ZONE)
def hm(t):return t.strftime('%I:%M %p').lstrip('0')
def project(az,alt):
 r=R*(90-alt)/90;a=radians(rotate(az))
 return round(CX-r*sin(a)),round(CY-r*cos(a))
def compass(az):
 return ('N','NNE','NE','ENE','E','ESE','SE','SSE','S','SSW','SW','WSW','W','WNW','NW','NNW')[round(az/22.5)%16]
def body(name,time,obs,air=True):
 eq=ax.Equator(getattr(ax.Body,name),time,obs,True,True)
 h=ax.Horizon(time,obs,eq.ra,eq.dec,ax.Refraction.Normal if air else ax.Refraction.Airless)
 az,alt=h.azimuth,h.altitude
 return dict(name=name,alt=round(alt,5),az=round(az,5),direction=compass(az),xy=project(az,alt) if alt>=0 else None)
def target(now,obs,button):
 if now.tzinfo is None:raise ValueError('Local time must include a UTC offset')
 now=now.astimezone(ZONE)
 sun=body('Sun',at(now),obs,False)
 if sun['alt']<=-6:return now,False
 if not button:return None,False
 dusk=local(ax.SearchAltitude(ax.Body.Sun,obs,ax.Direction.Set,at(now),1.5,-6))
 # Show 9 PM or the first half-hour slot at least half an hour after civil dusk.
 t=dusk.replace(hour=21,minute=0,second=0,microsecond=0)
 while t<dusk+timedelta(minutes=30):t+=timedelta(minutes=30)
 return t,True
def compute(now,button=False):
 obs=observer()
 date,preview=target(now,obs,button)
 if date is None:return None
 t=at(date)
 m=body('Moon',t,obs)
 sun=body('Sun',t,obs,False)
 direct=body('Moon',t,obs,False)
 az,alt=radians(direct['az']),radians(direct['alt'])
 delta=radians(sun['az'])-az;el=radians(sun['alt'])
 right=cos(el)*sin(delta);up=sin(el)*cos(alt)-cos(el)*sin(alt)*cos(delta)
 m['face']=[right,-up]
 az=radians(rotate(direct['az']))
 m['map_face']=[sin(az)*up-cos(az)*right,cos(az)*up+sin(az)*right]
 m['fraction']=ax.Illumination(ax.Body.Moon,t).phase_fraction
 # parallactic angle: how far celestial (and so lunar) north leans from
 # straight up, clockwise as seen; the textured Moon is turned by it
 eq=ax.Equator(ax.Body.Moon,t,obs,True,True)
 ha=radians((ax.SiderealTime(t)*15+obs.longitude-eq.ra*15)%360)
 phi,dec=radians(obs.latitude),radians(eq.dec)
 m['north']=round(degrees(atan2(sin(ha),tan(phi)*cos(dec)-sin(dec)*cos(ha))),2)
 phase=ax.MoonPhase(t)
 m['elongation']=round(phase,5)
 m['phase']=('New moon' if min(phase,360-phase)<6 else 'Full moon' if abs(phase-180)<6 else 'First quarter' if abs(phase-90)<6 else 'Last quarter' if abs(phase-270)<6 else ('Waxing ' if phase<180 else 'Waning ')+('gibbous' if 90<phase<270 else 'crescent'))
 for k,sign in [('rise',ax.Direction.Rise),('set',ax.Direction.Set)]:
  # Bracket the chart instant with the closest events on either side.
  limit=-2 if ((m['alt']>=-0.27)==(k=='rise')) else 2
  ev=ax.SearchRiseSet(ax.Body.Moon,obs,sign,t,limit)
  m[k]=local(ev).isoformat() if ev else None
 planets=[body(n,t,obs) for n in PLANETS]
 planets=sorted([b for b in planets if b['xy']],key=lambda b:-b['alt'])
 # meteor showers, lunar eclipses and close pairings tonight (add-on: events.py)
 events=sky_events.tonight(date,obs,ZONE,m,planets)
 return dict(time=date.isoformat(),preview=preview,requested_at=now.isoformat(),moon=m,planets=planets,events=events)
def stars(date):
 o=ephem.Observer();o.lat=str(os.environ['SUMMIT_LAT']);o.lon=str(os.environ['SUMMIT_LON'])
 o.date=date.astimezone(UTC).replace(tzinfo=None)
 o.pressure=1010;o.temp=10
 year=(date.year-2000)+(date.timetuple().tm_yday-1)/365.25
 out={}
 for hip,(ra,dec,mag,pr,pd) in STARS.items():
  star=ephem.FixedBody()
  star._epoch=ephem.J2000
  star._ra=radians(ra+pr*year/3600000/cos(radians(dec)))
  star._dec=radians(dec+pd*year/3600000)
  star.compute(o)
  alt=degrees(star.alt)
  if alt>0:out[int(hip)]=(*project(degrees(star.az),alt),mag)
 return out
@lru_cache(None)
def font(z):
 f=ImageFont.truetype(os.getenv('INTER_BOLD') or '/usr/share/fonts/opentype/inter/Inter-Bold.otf',z)
 try:
  axes=f.get_variation_axes()
  f.set_variation_by_axes([700 if a['name']==b'Weight' else a['default'] for a in axes])
 except (OSError,AttributeError):pass
 return f
@lru_cache(maxsize=256)
def ink(s,z=20,tr=0):
 im=Image.new('L',(1200,85),255);f=font(z);d=ImageDraw.Draw(im)
 if tr:
  x=5
  for c in s:
   d.text((round(x),65),c,font=f,anchor='ls',fill=0);x+=f.getlength(c)+tr
 else:d.text((4,4),s,font=f,anchor='lt',fill=0)
 b=im.point(lambda p:255 if p>137 else 0,mode='1')
 return b.crop(ImageChops.invert(b.convert('L')).getbbox())
@lru_cache(None)
def moon_map():
 # NASA LROC WAC colour mosaic (CGI Moon Kit) as grey, equirectangular,
 # longitude -180..180 left to right. Stretched for paper: the near side's
 # dark seas (~10th percentile) to 15% grey, bright highlands to white.
 im=Image.open(HERE/'moon.png').convert('L')
 lo,hi=81,175
 return im.point(lambda v:max(0,min(255,round(38+(v-lo)*217/(hi-lo))))),im.size
# 4x4 ordered (Bayer) dither: steadier than error diffusion on a small disk
BAYER=[[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]]
def textured(radius,frac,vec,north):
 """The Moon with its seas: the lit part shaded from the albedo map and
 dithered to black and white (4x4 ordered); night side and rim in ink. vec is
 the bright limb's direction and north the lunar north pole's angle from up,
 clockwise, both in the picture (y down)."""
 r=radius;tex,(W,H)=moon_map();px=tex.load()
 im=Image.new('1',(2*r+1,)*2,1)
 x0,y0=vec;l=hypot(x0,y0) or 1;x0/=l;y0/=l
 c=2*frac-1;s=sqrt(max(0,1-c*c))
 nq=radians(north);nx,ny=sin(nq),-cos(nq)   # north, in the picture
 ex,ey=cos(nq),sin(nq)                      # lunar east: right, with north up
 rim=(r-(3 if r>=30 else 2))**2
 for i in range(-r,r+1):
  for j in range(-r,r+1):
   rho=i*i+j*j
   if rho>r*r:continue
   ink=True
   if rho<rim:
    z=sqrt(r*r-rho)
    lit=s*(x0*i+y0*j)+c*z
    if lit>=0:
     u=(i*ex+j*ey)/r;v=(i*nx+j*ny)/r
     lon=degrees(atan2(u,z/r));lat=degrees(asin(max(-1,min(1,v))))
     a=px[min(W-1,int((lon+180)/360*W)),min(H-1,int((90-lat)/180*H))]/255
     a*=min(1,0.35+lit/(0.12*r))   # a slightly soft terminator
     ink=a*16<=BAYER[(j+r)%4][(i+r)%4]+0.5
   if ink:im.putpixel((i+r,j+r),0)
 return im
def disk(radius,frac,vec):
 r=radius;im=Image.new('1',(2*r+1,)*2,1)
 x,y=vec;l=hypot(x,y) or 1;x/=l;y/=l
 c=2*frac-1;s=sqrt(max(0,1-c*c))
 for i in range(-r,r+1):
  for j in range(-r,r+1):
   rho=i*i+j*j
   if rho<=r*r and (rho>=(r-(3 if r>=30 else 2))**2 or s*(x*i+y*j)+c*sqrt(r*r-rho)<0):im.putpixel((i+r,j+r),0)
 return im
def clear_badge(m):
 # A phase-aware replacement for the generic clear-night symbol.
 a=Image.new('1',(112,112),1);d=ImageDraw.Draw(a)
 if m['xy']:
  a.paste(textured(40,m['fraction'],m['face'],m.get('north',0)),(8,24))
  sparks=[(88,18,14),(99,47,9),(54,10,8)]
 else:
  sparks=[(46,50,35),(84,24,15),(83,77,21),(20,90,11),(13,22,8)]
 for x,y,r in sparks:
  b=max(2,r//5)
  d.polygon([(x,y-r),(x+b,y-b),(x+r,y),(x+b,y+b),(x,y+r),(x-b,y+b),(x-r,y),(x-b,y-b)],0)
 return a
def render(data):
 date=datetime.fromisoformat(data['time']).astimezone(ZONE);moon=data['moon']
 chart=Image.new('1',(1200,825),1);d=ImageDraw.Draw(chart);items=[]
 def lay(b,x,y,k,**attrs):
  x,y=round(x),round(y)
  assert x>=40 and y>=210 and x+b.width<=1160 and y+b.height<=746,(k,x,y,attrs)
  chart.paste(b,(x,y));items.append(dict(kind=k,x=x,y=y,w=b.width,h=b.height,**attrs))
 def tx(st,x,y,z=20,align='l',tr=0):
  b=ink(st,z,tr)
  xx=x-{'c':b.width/2,'l':0,'r':b.width}[align]
  lay(b,xx,y-b.height/2,'text',text=st,font='Inter',px=z,weight=700,tracking=tr,centerY=y,anchorX=x,textAlign=align)
 def rule(y):
  d.line((626,y,1159,y),0)
  items.append(dict(kind='rect',x=626,y=y,w=534,h=1,ink='black'))
 def dot(x,y,r,fill=0):
  d.ellipse((x-r,y-r,x+r,y+r),fill)
 def spark(x,y,r):
  d.polygon([(x,y-r),(x+2,y-2),(x+r,y),(x+2,y+2),(x,y+r),(x-2,y+2),(x-r,y),(x-2,y-2)],0)
 def pt(deg,r):return round(CX-sin(radians(deg))*r),round(CY-cos(radians(deg))*r)
 data['projection']=dict(center=[CX,CY],horizon_radius=R,deck_true_azimuth=DECK,deck='bottom',overhead='center')
 d.ellipse((CX-R,CY-R,CX+R,CY+R),outline=0,width=2)
 for i in range(72):
  d.line((pt(i*5,R-1),pt(i*5,R-(10 if i%9==0 else 6 if i%3==0 else 3))),0,width=2 if i%3==0 else 1)
 for deg,name in enumerate('NESW'):
  x,y=pt(rotate(90*deg),252)
  if min(rotate(deg*90)%180,180-rotate(deg*90)%180)>=15:tx(name,x,y,20,'c')
 for k in range(2):d.arc((CX-R-5-k,CY-R-5-k,CX+R+5+k,CY+R+5+k),37,143,0,1)
 for ang in (127,233):d.line((pt(ang,231),pt(ang,243)),0,3)
 d.polygon([(CX,CY+R-13),(CX-7,CY+R+2),(CX+7,CY+R+2)],0)
 cardinal=min('NESW',key=lambda n:abs((90*'NESW'.index(n)-DECK+180)%360-180))
 close=abs((90*'NESW'.index(cardinal)-DECK+180)%360-180)<15
 tx('DECK'+(' · '+cardinal if close else ''),CX,732,20,'c',2)
 tx('BEHIND'+(' · '+'SWNE'['NESW'.index(cardinal)] if close else ''),CX,220,20,'c',2)
 marks=stars(date);paths={};important=set()
 for label,rows in LINES.items():
  edges=[]
  for row in rows:
   for i,j in zip(row,row[1:]):
    if i in marks and j in marks:edges.append((i,j))
  if len(edges)<2:continue
  paths[label]=edges
  for i,j in edges:
   important.update([i,j]);d.line((marks[i][:2],marks[j][:2]),0,1)
 for i,(x,y,v) in marks.items():
  if hypot(x-CX,y-CY)>R-4:continue
  if v<=1.25:spark(x,y,7)
  elif v<2.2:dot(x,y,3)
  elif i in important or v<3:dot(x,y,2)
  elif v<4.1:dot(x,y,1)
  else:d.rectangle((x,y,x+1,y+1),0)
 dot(CX,CY,3,1);d.line((CX-4,CY,CX+4,CY),0);d.line((CX,CY-4,CX,CY+4),0)
 blockers=[]
 objects=[]
 if moon['xy']:
  x,y=moon['xy'];dot(x,y,16,1)
  chart.paste(disk(13,moon['fraction'],moon['map_face']),(x-13,y-13))
  blockers.append((x-17,y-17,x+17,y+17));objects.append(('Moon',x,y,19))
 for b in data['planets']:
  x,y=b['xy'];dot(x,y,11,1);dot(x,y,8);dot(x,y,5,1);dot(x,y,2)
  blockers.append((x-13,y-13,x+13,y+13));objects.append((b['name'],x,y,15))
 obstacles=[(x-4,y-4,x+4,y+4) for i,(x,y,v) in marks.items() if i in important or v<1.7]
 def intersects(a,b):return a[0]<b[2] and b[0]<a[2] and a[1]<b[3] and b[1]<a[3]
 def label(st,x,y,rad,const=False):
  b=ink(st);w,h=b.size
  best=None
  for extra in ([0,12,25,40,56] if const else [0,8,18,34,50,74]):
   for deg in (0,180,90,270,45,135,225,315,25,155,205,335,65,115,245,295):
    dx=cos(radians(deg));dy=sin(radians(deg))
    l=round(x+dx*(w/2+rad+extra)-w/2);t=round(y+dy*(h/2+rad+extra)-h/2)
    box=(l-4,t-4,l+w+4,t+h+4)
    if any(intersects(box,r) for r in blockers):continue
    if l<45 or l+w>586 or t<236 or t+h>718:continue
    outside=max(hypot(X-CX,Y-CY) for X in (l,l+w) for Y in (t,t+h))-R
    if outside>-4:continue
    cost=extra+sum(26 for o in obstacles if intersects(box,o))+(0 if deg in (0,180,90,270) else 5)
    if best is None or cost<best[0]:best=(cost,box,l,t)
    if cost==0:break
   if best and best[0]<=extra:break
  if not best or (const and best[0]>52):return False
  _,box,l,t=best;blockers.append(box)
  d.rectangle(box,1)
  lay(b,l,t,'sky-label',text=st,px=20,weight=700,font='Inter',category='constellation' if const else ('star' if st=='Polaris' else 'solar system'))
  return True
 for name,x,y,r in objects:label(name,x,y,r)
 # a meteor shower's radiant: a small burst, labelled with the shower
 for e in data.get('events',[]):
  if e.get('type')!='meteor-shower':continue
  o=ephem.Observer();o.lat=str(os.environ['SUMMIT_LAT']);o.lon=str(os.environ['SUMMIT_LON'])
  o.date=date.astimezone(UTC).replace(tzinfo=None);o.pressure=1010;o.temp=10
  star=ephem.FixedBody();star._epoch=ephem.J2000
  star._ra=radians(e['radiant'][0]);star._dec=radians(e['radiant'][1]);star.compute(o)
  ralt=degrees(star.alt);raz=degrees(star.az)
  e['radiant_alt']=round(ralt,2);e['radiant_az']=round(raz,2);e['radiant_direction']=compass(raz)
  if ralt<=0:continue
  x,y=project(raz,ralt)
  if hypot(x-CX,y-CY)>R-12:continue
  dot(x,y,12,1)
  for k in range(8):
   a=radians(k*45);d.line((x+4*cos(a),y+4*sin(a),x+10*cos(a),y+10*sin(a)),0,2)
  dot(x,y,2)
  blockers.append((x-12,y-12,x+12,y+12))
  label(e['short'],x,y,14)
 if 11767 in marks:
  x,y=marks[11767][:2]
  if not any(intersects((x-9,y-9,x+9,y+9),b) for b in blockers):
   dot(x,y,8,1);spark(x,y,8)
   blockers.append((x-8,y-8,x+8,y+8))
   label('Polaris',x,y,13)
 shown=[]
 for name,edges in paths.items():
  nodes={n for pair in edges for n in pair}
  if len(nodes)<4:continue
  x=sum(marks[n][0] for n in nodes)/len(nodes);y=sum(marks[n][1] for n in nodes)/len(nodes)
  if label(name,x,y,27,True):shown.append(name)
  if len(shown)>=5:break
 data['labels']=shown
 items.insert(0,dict(kind='sky-map',x=40,y=210,w=550,h=536,renderer='Sky/sky.py',**data))
 title=Image.open(HERE/'title-night-sky.png')
 lay(title,626,259-title.height//2,'bitmap',asset='title-night-sky.png')
 tx(('TONIGHT' if data['preview'] else 'FROM THE DECK'),1160,236,20,'r',2)
 tx(hm(date)+' '+date.tzname(),1160,276,26,'r')
 rule(311)
 lay(textured(57,moon['fraction'],moon['face'],moon.get('north',0)),627,331,'moon-phase',fraction=moon['fraction'],bright_direction=moon['face'])
 tx(moon['phase'],770,349,30)
 tx(f"{moon['fraction']:.0%} illuminated",770,391,26)
 where=f"{moon['alt']:.0f}° {moon['direction']}  ·  {relative(moon['az'])}" if moon['xy'] else 'Below the horizon'
 tx(where,770,430,20)
 for j,(k,key) in enumerate([('rise','Moonrise'),('set','Moonset')]):
  x=626+j*276;y=485
  tx(key.upper(),x,y,20,'l',2)
  t=datetime.fromisoformat(moon[k])+timedelta(seconds=30) if moon[k] else None
  tx(t.strftime('%a')+'  '+hm(t) if t else '—',x,y+38,26)
 rule(556)
 tx('PLANETS',626,585,20,'l',2)
 tx('FACING '+compass(DECK),1160,585,20,'r',2)
 planets=data['planets'];events=data.get('events',[])
 # with events below, three or more planets go two to a row
 compact=len(planets)>4 or (bool(events) and len(planets)>2)
 if not planets:tx('None at this hour',626,637,26)
 for i,b in enumerate(planets):
  if compact:
   x=626+(i%2)*276;y=628+(i//2)*37
   tx(b['name'],x,y,26)
   tx(f"{b['alt']:.0f}° {b['direction']}",x+245,y,20,'r')
  else:
   y=628+i*37
   tx(b['name'],626,y,26)
   tx(f"{b['alt']:.0f}° {b['direction']}",809,y,20)
   tx(relative(b['az']),1160,y,20,'r')
 rows=((len(planets)+1)//2 if compact else len(planets)) or 1
 last=628+(rows-1)*37
 slots=[y for y in (697,726) if y>=last+32]
 if events:
  for e,y in zip(events[-len(slots):] if len(slots)<len(events) else events,slots[-len(events):]):
   t=e['text']
   while ink(t).width>512 and ' (' in t:t=t[:t.rindex(' (')]
   while ink(t).width>512 and ', ' in t:t=t[:t.rindex(', ')]
   while ink(t).width>512 and ' ' in t:t=t[:t.rindex(' ')]
   spark(634,y,8)
   tx(t,648,y,20)
   items.append(dict(kind='event',type=e['type'],text=t,centerY=y))
 elif len(planets)<3:
  tx('Center is overhead. The rim is the horizon.',626,724,20)
 return chart.crop((40,210,1160,746)),items
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser()
 p.add_argument('--at',type=datetime.fromisoformat,default=datetime.now(ZONE))
 p.add_argument('--button',action='store_true')
 p.add_argument('--out',type=Path,default=Path('night'))
 args=p.parse_args()
 result=compute(args.at,args.button)
 if not result:
  print('SKIP');raise SystemExit(3)
 panel,items=render(result)
 panel.save(args.out.with_suffix('.png'))
 args.out.with_suffix('.bin').write_bytes(bytes(v^255 for v in panel.tobytes()))
 args.out.with_suffix('.json').write_text(json.dumps(items,indent=1,ensure_ascii=False))
 if not result['preview']:
  badge=clear_badge(result['moon'])
  args.out.with_suffix('.clear.bin').write_bytes(bytes(v^255 for v in badge.tobytes()))
 print('PREVIEW' if result['preview'] else 'NIGHT',result['time'])
