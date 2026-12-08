from tests.kernel_locality import trial,measure,save


if __name__=='__main__':
    rows=[]
    for seed in (42,43,97):
        c,grid,ref=trial(seed,n=32,m=64,steps=20)
        for buf in (12,16):
            rows.append(dict(seed=seed,**measure(ref,c,grid,'D',8,buf,2)))
        save('phase3a-resolution',rows)

    rows=[]
    for end,steps in ((.04,20),(1.,64)):
        c,grid,ref=trial(97,amp=1.,n=32,m=64,steps=steps,end=end)
        rows.append(dict(seed=97,end=end,**measure(ref,c,grid,'D',8,12,2)))
        save('final-configuration-original',rows)
