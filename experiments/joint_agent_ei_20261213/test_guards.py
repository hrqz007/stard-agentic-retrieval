from agent import act,apply_choice,json
from joint import protect

def msg(name,arguments):
    fn=dict(name=name,arguments=json.dumps(arguments))
    return dict(status="ok",message=dict(tool_calls=[dict(type="function",id="test",function=fn)]))

def main():
    z=dict(Joint=[1,2,3],n=3,locked=[1,2],alias={"11":4,"12":3,"13":2},
           incoming=["11"],outgoing=["12"])
    assert act(z,msg("keep",{}),False)==("keep",{})
    spec={"add":"11","remove":"12"}
    assert act(z,msg("exchange",spec),False)==("exchange",spec)
    assert apply_choice(z,"11","12",[1,2,3,4])==[1,2,4]
    assert act(z,msg("read_more",{"ids":["11"]}),False)[0]=="read_more"
    for name,args,second in [
         ("read_more",{"ids":["11"]},True),("read_more",{"ids":["11","11"]},False),
         ("read_more",{"ids":["999"]},False),("read_more",{"ids":[]},False),
         ("exchange",{"add":11,"remove":"12"},False),
         ("exchange",{"add":"11","remove":"13"},True),
         ("exchange",{"add":"11","remove":"12","extra":0},False),
         ("keep",{"unexpected":1},False),("unknown",{},False)]:
        assert act(z,msg(name,args),second)==("fallback",{})
    assert act(z,{"status":"timeout"},False)[0]=="fallback"
    two=msg("keep",{})
    two["message"]["tool_calls"]*=2
    assert act(z,two,False)[0]=="fallback"
    for add,drop,univ in [("11","13",[1,2,3,4]),("11","12",[1,2,3]),("12","11",[1,2,3,4])]:
        try:
            apply_choice(z,add,drop,univ)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid operation accepted")
    # Locked positions must stay protected even if the action list were malformed.
    try:
        apply_choice({**z,"outgoing":["13"]},"11","13",[1,2,3,4])
    except ValueError:
        pass
    else:
        raise AssertionError("overwrote a locked item")
    f=dict(a=[1,2,3,4,5],b=[1,2,6,7,8],x={"F":[1]},candidates={2:[1,2]})
    assert protect(f,2,2)==({1,2},{1,2},0,0)
    core,locks,q,short=protect(f,2,4)
    assert core=={1,2} and locks=={1,2,3,6} and q==1 and short==0
    print("action guards, conservation and core/branch checks passed")
if __name__=="__main__":
    main()
