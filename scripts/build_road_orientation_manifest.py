#!/usr/bin/env python3
"""Preserve raw SHP way directions before GAMA normalizes closed geometry."""
import hashlib
import json
from pathlib import Path
import re
import shapefile
from pyproj import Transformer

ROOT=Path(__file__).resolve().parents[1]

def direction(tags):
    values=dict(re.findall(r'"([^"]+)"=>"([^"]*)"',tags));v=values.get('oneway:motorcar',values.get('oneway:motor_vehicle',values.get('oneway:vehicle',values.get('oneway'))))
    if v in ('yes','true','1'):return 1
    if v=='-1':return -1
    if v in ('no','false','0'):return 0
    if v is not None:raise ValueError('Unsupported oneway value: '+v)
    return 1 if values.get('junction')=='roundabout' else 0


def main():
    source=ROOT/'includes/line.shp';reader=shapefile.Reader(str(source),encodingErrors='replace')
    zone=int((reader.bbox[0]+reader.bbox[2]+360)/12)+1;epsg=32600+zone;project=Transformer.from_crs(4326,epsg,always_xy=True);ways={}
    for item in reader.iterShapeRecords():
        identity=str(item.record[0]);tags=str(item.record[1]);d=direction(tags)
        if identity in ways:raise ValueError('Ambiguous duplicate way identity')
        if len(item.shape.parts)!=1:raise ValueError('Multipart source way requires explicit handling')
        values=dict(re.findall(r'"([^"]+)"=>"([^"]*)"',tags))
        access_key=next((key for key in ('motorcar','motor_vehicle','vehicle','access') if key in values),None)
        access_value=values[access_key] if access_key else 'unspecified'
        row={'direction':d,'tags':tags,'motorcar_access_key':access_key or '', 'motorcar_access':access_value}
        if d:row['points']=[list(project.transform(*p[:2])) for p in item.shape.points]
        ways[identity]=row
    report={'schema':'raw-osm-motorcar-orientation-access-v2','projected_epsg':epsg,'native_y_sign':-1,'geometry_tolerance_metres':1e-3,
            'source_hashes':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(source.parent.glob('line.*'))},
            'assumptions':'Car-specific oneway overrides generic direction; explicit motorcar/motor_vehicle/vehicle/access=no is excluded from the production osm_oneway graph. Private/destination/unknown rights and missing/truncated tags are unresolved; diagnostic graph inclusion is not proof of permission. No turn restriction or verified station-entrance dataset.',
            'ways':ways}
    target=ROOT/'configs/gama/road_orientation.json';target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'ways':len(ways),'directed_ways':sum(bool(v['direction']) for v in ways.values()),'projected_epsg':epsg,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}))


if __name__=='__main__':main()
