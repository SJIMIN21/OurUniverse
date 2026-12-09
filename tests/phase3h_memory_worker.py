"""Fresh short-force-only worker RSS measurement."""
import json
import resource
import sys
import numpy as np
from engine.model import Config
from engine.treepm_research import TreePM
from research.scalable_regional import tile


class LocalPairs:
    pairs=TreePM.pairs
    def __init__(self,c):
        self.c,self.h,self.cut,self.scale=c,.56,12.5,2.5


def main():
    data=np.load(sys.argv[1])
    c=Config(float(data['box']),int(data['mesh']),.315,int(data['n']))
    units={'darwin':2**20,'linux':1024}
    def rss():
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/units[sys.platform]
    baseline=rss()
    tile(LocalPairs(c),data['x'],data['p'],data['long'],data['own'],
         float(data['a']),float(data['b']),.01,dict(short_calls=0,substeps=0,rejected=0))
    print(json.dumps(dict(baseline_mib=baseline,peak_mib=rss())))
