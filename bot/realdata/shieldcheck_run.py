import sys,os;sys.path.insert(0,'.')
import apptest
d=apptest.collect_cached('recordings/'+sys.argv[1],'brain.py',{'XR_SHIELD':'100','XR_SHIELD_LOG':'1','XR_HARD0':'0.95','XR_HZ2_VLAT':'7','XR_HZ_LEAD':'0.10','XR_IMIT':'0'})
print('ROWS',len(d['rows']),d['rows'][0]['t'],d['rows'][-1]['t'])
