"""Download Raleigh's 2024 LiDAR building heights into a work folder: python3 tools/download_buildings.py <folder>"""
import sys,os
os.makedirs(sys.argv[1],exist_ok=True);os.chdir(sys.argv[1])
import json,urllib.request,urllib.parse,concurrent.futures as cf,time
U='https://services.arcgis.com/v400IkDOw1ad7Yad/ArcGIS/rest/services/COR_Buildings_Height/FeatureServer/0/query?'
def page(i):
    p=dict(where=f'OBJECTID>{i*2000} AND OBJECTID<={(i+1)*2000}',outFields='OBJECTID,DESCRIPTION,BLDGHEIGHT,EAVEHEIGHT,ROOFFORM,BASEELEV,Highrise,Shape__Area',outSR=4326,geometryPrecision=6,maxAllowableOffset=0.000002,f='json')
    for k in range(4):
        try:
            d=json.load(urllib.request.urlopen(U+urllib.parse.urlencode(p),timeout=25))
            if 'features' in d: 
                json.dump(d['features'],open(f'p{i:03}.json','w')); return len(d['features']),d.get('exceededTransferLimit')
        except Exception as e: err=e
        time.sleep(1+k)
    return 0,str(err)
m=json.load(urllib.request.urlopen(U+'where=1%3D1&f=json&outStatistics='+urllib.parse.quote('[{"statisticType":"max","onStatisticField":"OBJECTID","outStatisticFieldName":"m"}]')))['features'][0]['attributes']
mx=list(m.values())[0]; t=time.time()
with cf.ThreadPoolExecutor(8) as ex: r=list(ex.map(page,range(mx//2000+1)))
print('max',mx,'got',sum(a for a,_ in r),[x for x in r if x[1]][:5],round(time.time()-t))
