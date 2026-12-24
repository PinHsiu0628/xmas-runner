"""One block of ice was sometimes measured twice, its front and its back 2.5-4.5 m apart (12/24, seen in the pictures at
154509 3,880 m: one block). Keep the first.   python realdata/joinice.py   (safe to run again)"""
import json,os
p=os.path.dirname(os.path.abspath(__file__))+'/course.json';D=json.load(open(p));n=0
for q in D['pieces']:
    ice=[]
    for o in sorted((o for o in q['objects'] if o[0]=='ice'),key=lambda o:o[1]):
        if any(0<o[1]-a[1]<5 and min(a[3],o[3])-max(a[2],o[2])>.3 for a in ice): q['objects'].remove(o);n+=1
        else: ice.append(o)
json.dump(D,open(p,'w'));print(n,'second halves removed')
