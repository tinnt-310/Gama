package evstation.ranrkernel;

import java.util.*;

/** Pure, serializable station state. Time: seconds; energy: kWh; power: source-side kW.
 * No GAMA, I/O, wall clock, global mutable state or random draws in the service engine.
 */
public final class VinfastInfrastructure {
    static final List<String> TELEMETRY_TOTALS=List.of("movement_kwh","movement_m","ev_kwh","transfer_loss_kwh","grid_kwh","dock_loss_kwh",
        "travel_seconds","service_seconds","recharge_seconds","dock_wait_seconds","other_seconds");
    static double n(Map<?,?> m,String k,double d){Object v=m.get(k);if(v==null)return d;if(!(v instanceof Number))throw new IllegalArgumentException("Numeric field "+k+" received "+v+" ("+v.getClass().getSimpleName()+")");return ((Number)v).doubleValue();}
    static String text(Map<?,?> m,String k,String d){return m.containsKey(k)?String.valueOf(m.get(k)):d;}
    @SuppressWarnings("unchecked") static Map<String,Object> m(Object v){return (Map<String,Object>)v;}
    @SuppressWarnings("unchecked") static List<Map<String,Object>> rows(Object v){return (List<Map<String,Object>>)v;}
    static Map<String,Object> record(Object... a){Map<String,Object> r=new LinkedHashMap<>(Math.max(16,(a.length/2)*4/3+1));for(int i=0;i<a.length;i+=2)r.put((String)a[i],a[i+1]);return r;}
    static Object copy(Object v){if(v instanceof Map){Map<String,Object> r=new LinkedHashMap<>(Math.max(16,((Map<?,?>)v).size()*4/3+1));((Map<?,?>)v).forEach((k,x)->r.put(String.valueOf(k),copy(x)));return r;}if(v instanceof List){List<Object> r=new ArrayList<>(((List<?>)v).size());for(Object x:(List<?>)v)r.add(copy(x));return r;}return v;}
    static double boundary(double now,double duration){double at=now+duration;return at-now<duration?Math.nextUp(at):at;}
    static void require(boolean condition,String reason){if(!condition)throw new IllegalArgumentException(reason);}

    /** Station telemetry is a reduction of the authoritative per-robot ledgers.
     * Independently accumulating the same increments at station and robot level
     * drifts with their different addition orders over long physical episodes.
     * These totals never drive event ordering, SOC, dispatch, power or RNG.
     */
    static void synchronizeTelemetry(Map<String,Object> state){
        for(String key:TELEMETRY_TOTALS){
            double sum=0.0,correction=0.0;
            for(Map<String,Object> robot:rows(state.get("robots"))){
                double value=n(robot,key,0.0);require(Double.isFinite(value),"nonfinite robot telemetry "+key);
                double adjusted=value-correction,next=sum+adjusted;
                correction=(next-sum)-adjusted;sum=next;
            }
            state.put(key,sum);
        }
    }
    static Map<String,Object> exactTelemetry(Map<?,?> input){
        Map<String,Object> state=m(copy(input.get("state")));
        synchronizeTelemetry(state);
        state.put("telemetry_encoding","binary64-hex-v1");
        Map<String,Object> exact=new LinkedHashMap<>();
        for(String key:TELEMETRY_TOTALS)exact.put(key,Double.toHexString(n(state,key,0.0)));
        state.put("telemetry_binary64",exact);
        for(Map<String,Object> robot:rows(state.get("robots"))){
            Map<String,Object> fields=new LinkedHashMap<>();
            for(String key:TELEMETRY_TOTALS)fields.put(key,Double.toHexString(n(robot,key,0.0)));
            fields.put("energy",Double.toHexString(n(robot,"energy",0.0)));
            robot.put("telemetry_binary64",fields);
        }
        return state;
    }

    public static Map<String,Object> fleet(Map<?,?> input){
        Map<String,Object> cfg=m(input.get("config"));List<Map<String,Object>> profiles=rows(cfg.get("profiles"));
        String category=text(input,"category","private");require(category.equals("private")||category.equals("taxi"),"EV category");
        int count=(int)n(input,"count",category.equals("taxi")?700:1000),id=(int)n(input,"id",0);
        require(count>=0,"negative fleet count");int base=category.equals("taxi")?20000:10000;
        int total=0;String field=category+"_count";for(Map<String,Object> p:profiles)total+=(int)n(p,field,0);
        int[] counts=new int[profiles.size()];long[] fractions=new long[counts.length];int assigned=0;
        for(int i=0;i<counts.length;i++){long product=(long)count*(long)n(profiles.get(i),field,0);counts[i]=(int)(product/total);fractions[i]=product%total;assigned+=counts[i];}
        while(assigned<count){int best=0;for(int i=1;i<counts.length;i++)if(fractions[i]>fractions[best])best=i;counts[best]++;fractions[best]=-1;assigned++;}
        // A local seeded Fisher-Yates permutation, independent of mobility and prediction RNG.
        int[] roster=new int[count];int k=0;for(int i=0;i<counts.length;i++)for(int j=0;j<counts[i];j++)roster[k++]=i;
        long seed=Double.doubleToLongBits(n(input,"seed",42))^(category.equals("taxi")?0x564654415849L:0x564650524956L);
        SplittableRandom rng=new SplittableRandom(seed);for(int i=count-1;i>0;i--){int j=rng.nextInt(i+1),v=roster[i];roster[i]=roster[j];roster[j]=v;}
        int index=id-base,chosen=-1;
        if(index>=0&&index<count)chosen=roster[index];
        else { // Exogenous inbound vehicles use a separate identity-keyed draw.
            int draw=new SplittableRandom(seed^((long)id*0x9e3779b97f4a7c15L)).nextInt(total),c=0;
            for(int i=0;i<counts.length;i++){c+=(int)n(profiles.get(i),field,0);if(draw<c){chosen=i;break;}}
        }
        Map<String,Object> result=m(copy(profiles.get(chosen)));result.put("vehicle_model",category.equals("taxi")&&text(result,"key","").equals("vf5")?"Herio Green":(text(result,"key","").equals("vf5")?"VF 5":result.get("name")));
        result.put("charging_efficiency",.9);return result;
    }

    static final class Engine {
        final Map<String,Object> s,c;final List<Map<String,Object>> robots,jobs,events;double clock;
        // Derived only inside one invocation; never serialized, shared or RNG-backed.
        Map<String,Map<String,Object>> jobIndex;
        List<Map<String,Object>> orderedArrivals;
        Map<String,Object> indexedJob(String id){
            if(jobIndex==null){jobIndex=new HashMap<>(Math.max(16,jobs.size()*4/3+1));
                for(Map<String,Object> j:jobs)jobIndex.putIfAbsent(text(j,"id",""),j);}
            return jobIndex.get(id);
        }
        List<Map<String,Object>> arrivals(){
            if(orderedArrivals==null){orderedArrivals=new ArrayList<>(jobs);
                orderedArrivals.sort(Comparator.comparingDouble(j->n(j,"at",0)));}
            return orderedArrivals;
        }
        Engine(Map<String,Object> state){s=state;c=m(s.get("config"));robots=rows(s.get("robots"));jobs=rows(s.get("jobs"));events=new ArrayList<>();s.put("events",events);clock=n(s,"clock",0);}
        double cfg(String k){return n(c,k,0);}
        String state(Map<String,Object> r){return text(r,"state","IDLE");}
        void event(String type,Map<String,Object> j,Map<String,Object> r){events.add(record("type",type,"at",clock,"at_seconds_hex",Double.toHexString(clock),"id",j==null?"":j.get("id"),"robot",r==null?-1:r.get("id"),
            "robot_state",r==null?"":state(r),"job_status",j==null?"":text(j,"status","pending"),"robot_energy_kwh",r==null?-1.0:n(r,"energy",0),"robot_soc_percent",r==null?-1.0:100*n(r,"energy",0)/cfg("capacity_kwh"),
            "x_m",r==null?-1.0:n(r,"x",0),"y_m",r==null?-1.0:n(r,"y",0),"dock",r==null?-1:n(r,"dock",-1),"parking",j==null?-1:n(j,"parking",-1),
            "remaining_distance_m",r==null?0.0:n(r,"remaining_distance",0),"due_seconds",r==null?-1.0:n(r,"due",-1),"target_x_m",r==null?-1.0:n(r,"tx",n(r,"x",0)),"target_y_m",r==null?-1.0:n(r,"ty",n(r,"y",0)),"delivered_kwh",j==null?0.0:n(j,"delivered",0)));}
        Map<String,Object> job(Map<String,Object> r){return indexedJob(text(r,"job",""));}
        double distance(double x,double y,double tx,double ty){return Math.abs(x-tx)+Math.abs(y-ty);}
        double[] bay(int i){return new double[]{cfg("bay_origin_x_m")+(i%(int)cfg("layout_columns"))*cfg("bay_spacing_m"),cfg("bay_origin_y_m")+(i/(int)cfg("layout_columns"))*cfg("bay_spacing_m")};}
        double[] dock(int i){return new double[]{i*cfg("dock_spacing_m"),0};}
        int nearest(double x,double y){int best=0;double dist=Double.POSITIVE_INFINITY;for(int i=0;i<(int)cfg("docks");i++){double[] p=dock(i);double d=distance(x,y,p[0],p[1]);if(d<dist){dist=d;best=i;}}return best;}
        double returnEnergy(double x,double y){double[] p=dock(nearest(x,y));return (distance(x,y,p[0],p[1])+(cfg("docks")-1)*cfg("dock_spacing_m"))*cfg("movement_kwh_per_m");}
        void move(Map<String,Object> r,double x,double y,String phase){double d=distance(n(r,"x",0),n(r,"y",0),x,y);r.put("tx",x);r.put("ty",y);r.put("remaining_distance",d);r.put("state",phase);r.put("due",boundary(clock,d/cfg("speed_mps")));event("movement_started",job(r),r);}
        void replenish(Map<String,Object> r){
            int d=nearest(n(r,"x",0),n(r,"y",0));double[] p=dock(d);
            if(n(r,"energy",0)+1e-10<returnEnergy(n(r,"x",0),n(r,"y",0))){r.put("state","OUT_OF_SERVICE");event("robot_out_of_service",null,r);return;}
            r.put("dock",-1);move(r,p[0],p[1],"MOVING_TO_DOCK");
        }
        void release(Map<String,Object> j,Map<String,Object> r,String status){
            j.put("status",status);j.put("finish",clock);j.put("parking",-1);
            event(status.equals("completed")?"completed":"failed",j,r);
            if(r!=null){r.put("job","");r.put("state","IDLE");r.put("due",-1.0);}
        }
        boolean active(Map<String,Object> j){String status=text(j,"status","pending");return !status.equals("completed")&&!status.equals("cancelled")&&!status.equals("infeasible");}
        void add(Map<?,?> input){
            String id=text(input,"id","");require(!id.isEmpty(),"request identity required");
            for(Map<String,Object> old:jobs)require(!text(old,"id","").equals(id),"duplicate request "+id);
            double at=n(input,"at",clock),e=n(input,"energy",0),power=n(input,"max_kw",0);
            require(Double.isFinite(at)&&at>=clock&&Double.isFinite(e)&&e>=0&&Double.isFinite(power)&&power>0,"invalid robot request");
            double capacity=n(input,"capacity",18.64),soc=n(input,"soc",0);
            require(Double.isFinite(capacity)&&capacity>0&&e<=capacity+1e-8&&Double.isFinite(soc)&&soc>=0&&soc<=100,"EV capacity/SOC bounds");
            jobs.add(record("id",id,"token",text(input,"token",""),"at",at,"energy",e,"remaining",e,"delivered",0.0,"max_kw",power,"soc",n(input,"soc",0),"capacity",n(input,"capacity",18.64),"stop",n(input,"stop",1e100),"status","pending","parking",-1,"robot",-1,"start",-1.0,"finish",-1.0,"charge_finish",-1.0));
            orderedArrivals=null;if(jobIndex!=null)jobIndex.put(id,jobs.get(jobs.size()-1));
        }
        boolean settle(){
            boolean changed=false;
            // Cancellations precede assignments at the same timestamp; transitions are stable by robot ID.
            for(Map<String,Object> j:jobs)if(active(j)&&n(j,"stop",1e100)<=clock){
                Map<String,Object> owner=null;for(Map<String,Object> r:robots)if(text(r,"job","").equals(j.get("id")))owner=r;
                if(owner==null){release(j,null,"cancelled");changed=true;}
                else if(!state(owner).equals("DISCONNECTING")){j.put("terminal","cancelled");owner.put("state","DISCONNECTING");owner.put("due",clock+cfg("disconnect_seconds"));event("cancel_pending_release",j,owner);changed=true;}
            }
            for(Map<String,Object> r:robots){String st=state(r);if(n(r,"due",-1)<0||n(r,"due",-1)>clock)continue;
                Map<String,Object> j=job(r);
                switch(st){
                    case "MOVING_TO_EV":r.put("state","CONNECTING");r.put("due",clock+cfg("connect_seconds"));event("arrived_at_ev",j,r);changed=true;break;
                    case "CONNECTING":
                        r.put("state","CHARGING_EV");r.put("due",-1.0);j.put("status","charging");j.put("start",clock);event("started",j,r);changed=true;break;
                    case "CHARGING_EV":
                        if(n(j,"remaining",0)==0.0){j.put("charge_finish",clock);r.put("state","DISCONNECTING");r.put("due",clock+cfg("disconnect_seconds"));changed=true;}break;
                    case "DISCONNECTING":release(j,r,text(j,"terminal","completed"));changed=true;break;
                    case "MOVING_TO_DOCK":r.put("state",n(r,"dock",-1)>=0?"RECHARGING":"WAITING_FOR_DOCK");r.put("wait_since",clock);r.put("due",-1.0);event("arrived_at_dock",null,r);changed=true;break;
                    case "RECHARGING":
                        if(n(r,"energy",0)>=cfg("capacity_kwh")*cfg("recharge_target_soc")-1e-10){r.put("state","IDLE");r.put("dock",-1);r.put("due",-1.0);event("recharged",null,r);changed=true;}break;
                    default:break;
                }
            }
            // Charging completion has a dynamically computed due time, including across partial advances.
            for(Map<String,Object> r:robots)if(state(r).equals("CHARGING_EV")&&n(job(r),"remaining",0)==0.0){Map<String,Object> j=job(r);j.put("charge_finish",clock);r.put("state","DISCONNECTING");r.put("due",clock+cfg("disconnect_seconds"));event("transfer_completed",j,r);changed=true;}
            for(Map<String,Object> r:robots)if(state(r).equals("RECHARGING")&&n(r,"energy",0)>=cfg("capacity_kwh")*cfg("recharge_target_soc")){
                r.put("state","IDLE");r.put("dock",-1);r.put("due",-1.0);event("recharged",null,r);changed=true;
            }
            Set<Integer> occupied=new HashSet<>();for(Map<String,Object> j:jobs)if((int)n(j,"parking",-1)>=0)occupied.add((int)n(j,"parking",-1));
            List<Map<String,Object>> arrivals=arrivals();
            for(Map<String,Object> j:arrivals)if(text(j,"status","").equals("pending")&&n(j,"at",0)<=clock){
                if(occupied.size()>=(int)cfg("parking"))break;
                int slot=0;while(occupied.contains(slot))slot++;occupied.add(slot);j.put("parking",slot);j.put("status","waiting");event("parked",j,null);changed=true;
            }
            for(Map<String,Object> j:arrivals)if(text(j,"status","").equals("waiting")){
                double[] p=bay((int)n(j,"parking",0));double output=n(j,"remaining",0)/cfg("transfer_efficiency"),reserve=cfg("capacity_kwh")*cfg("reserve_soc");
                // Reject permanently infeasible work instead of infinite recharge cycles.
                double bestFromDock=Double.POSITIVE_INFINITY;for(int d=0;d<(int)cfg("docks");d++){double[] q=dock(d);bestFromDock=Math.min(bestFromDock,distance(q[0],q[1],p[0],p[1])*cfg("movement_kwh_per_m"));}
                double attainable=cfg("capacity_kwh")*cfg("recharge_target_soc");
                if(cfg("grid_limit_kw")==0){attainable=0;for(Map<String,Object> r:robots)attainable=Math.max(attainable,n(r,"energy",0));}
                if(output+returnEnergy(p[0],p[1])+bestFromDock+reserve>attainable+1e-10){release(j,null,"infeasible");changed=true;continue;}
                Map<String,Object> chosen=null;
                for(Map<String,Object> r:robots)if(state(r).equals("IDLE")){
                    double need=output+returnEnergy(p[0],p[1])+reserve+distance(n(r,"x",0),n(r,"y",0),p[0],p[1])*cfg("movement_kwh_per_m");
                    if(n(r,"energy",0)+1e-10>=need){chosen=r;break;}
                    if(n(r,"energy",0)<cfg("capacity_kwh")*cfg("recharge_target_soc")-1e-10){replenish(r);changed=true;}
                }
                if(chosen==null)break; // Strict FIFO for temporarily unavailable work.
                chosen.put("state","ASSIGNED");chosen.put("job",j.get("id"));j.put("robot",chosen.get("id"));j.put("status","assigned");event("assigned",j,chosen);move(chosen,p[0],p[1],"MOVING_TO_EV");changed=true;
            }
            for(Map<String,Object> r:robots)if(state(r).equals("IDLE")&&n(r,"energy",0)<cfg("capacity_kwh")*cfg("reserve_soc")+returnEnergy(n(r,"x",0),n(r,"y",0))+1e-10){replenish(r);changed=true;}
            List<Map<String,Object>> waiting=new ArrayList<>();for(Map<String,Object> r:robots)if(state(r).equals("WAITING_FOR_DOCK"))waiting.add(r);
            waiting.sort(Comparator.comparingDouble(r->n(r,"wait_since",0)));
            Set<Integer> docks=new HashSet<>();for(Map<String,Object> r:robots)if(n(r,"dock",-1)>=0)docks.add((int)n(r,"dock",-1));
            for(Map<String,Object> r:waiting){int chosen=-1;double best=Double.POSITIVE_INFINITY;
                for(int d=0;d<(int)cfg("docks");d++)if(!docks.contains(d)){double[] q=dock(d);double dist=distance(n(r,"x",0),n(r,"y",0),q[0],q[1]);if(dist<best){best=dist;chosen=d;}}
                if(chosen<0)break;
                // Waiting robots reached the common dock access point. Route to the actual free dock.
                double[] q=dock(chosen);if(best>0){r.put("dock",chosen);docks.add(chosen);move(r,q[0],q[1],"MOVING_TO_DOCK");r.put("wait_since",clock);changed=true;continue;}
                r.put("dock",chosen);r.put("state","RECHARGING");r.put("due",-1.0);docks.add(chosen);event("recharge_started",null,r);changed=true;
            }
            return changed;
        }
        double evPower(Map<String,Object> r){return cfg("service_factor")*Math.min(cfg("ev_power_kw"),n(job(r),"max_kw",0));}
        double gridRate(Map<String,Object> r,int recharging){return recharging==0?0:Math.min(cfg("dock_power_kw"),cfg("grid_limit_kw")*cfg("grid_factor")/recharging);}
        void advance(double until){
            require(Double.isFinite(until)&&until>=clock,"robot service clock reversed");
            for(int iteration=0;;iteration++){
                require(iteration<1000000,"robot state failed to make progress");
                boolean changed=settle();if(changed)continue;if(clock>=until)break;
                double next=until;int charging=0;for(Map<String,Object> r:robots)if(state(r).equals("RECHARGING"))charging++;
                for(Map<String,Object> j:jobs)if(active(j)){if(n(j,"at",0)>clock)next=Math.min(next,n(j,"at",0));if(n(j,"stop",1e100)>clock)next=Math.min(next,n(j,"stop",1e100));}
                for(Map<String,Object> r:robots){String st=state(r);double due=n(r,"due",-1);if(due>clock)next=Math.min(next,due);
                    if(st.equals("CHARGING_EV")&&evPower(r)>0)next=Math.min(next,boundary(clock,n(job(r),"remaining",0)*3600/(cfg("transfer_efficiency")*evPower(r))));
                    if(st.equals("RECHARGING")&&gridRate(r,charging)>0)next=Math.min(next,boundary(clock,(cfg("capacity_kwh")*cfg("recharge_target_soc")-n(r,"energy",0))*3600/(cfg("dock_efficiency")*gridRate(r,charging))));
                }
                if(next<=clock)next=Math.nextUp(clock);require(next<=until,"unrepresentable robot boundary");double dt=next-clock;
                for(Map<String,Object> r:robots){String st=state(r);
                    double observed=Math.max(0,Math.min(next,n(c,"metric_until_seconds",1e100))-Math.max(clock,n(c,"metric_from_seconds",0)));
                    String metric=st.equals("CHARGING_EV")?"service_seconds":(st.equals("RECHARGING")?"recharge_seconds":(st.equals("WAITING_FOR_DOCK")?"dock_wait_seconds":(st.startsWith("MOVING")?"travel_seconds":"other_seconds")));
                    r.put(metric,n(r,metric,0)+observed);r.put("lifetime_"+metric,n(r,"lifetime_"+metric,0)+dt);
                    if(st.equals("MOVING_TO_EV")||st.equals("MOVING_TO_DOCK")){
                        double remaining=n(r,"remaining_distance",0),d=Math.min(remaining,cfg("speed_mps")*dt),left=d;
                        double x=n(r,"x",0),y=n(r,"y",0),tx=n(r,"tx",0),ty=n(r,"ty",0),dx=Math.min(Math.abs(tx-x),left);x+=Math.signum(tx-x)*dx;left-=dx;y+=Math.signum(ty-y)*left;
                        r.put("x",x);r.put("y",y);r.put("remaining_distance",Math.max(0,remaining-d));r.put("energy",n(r,"energy",0)-d*cfg("movement_kwh_per_m"));
                        r.put("movement_m",n(r,"movement_m",0)+d);r.put("movement_kwh",n(r,"movement_kwh",0)+d*cfg("movement_kwh_per_m"));
                    }else if(st.equals("CHARGING_EV")){
                        Map<String,Object> j=job(r);double e=Math.min(n(j,"remaining",0),cfg("transfer_efficiency")*evPower(r)*dt/3600),out=e/cfg("transfer_efficiency");
                        j.put("remaining",Math.max(0,n(j,"remaining",0)-e));j.put("delivered",n(j,"delivered",0)+e);r.put("energy",n(r,"energy",0)-out);
                        r.put("ev_kwh",n(r,"ev_kwh",0)+e);r.put("transfer_loss_kwh",n(r,"transfer_loss_kwh",0)+out-e);
                    }else if(st.equals("RECHARGING")){
                        double grid=Math.min(gridRate(r,charging)*dt/3600,(cfg("capacity_kwh")*cfg("recharge_target_soc")-n(r,"energy",0))/cfg("dock_efficiency")),stored=cfg("dock_efficiency")*grid;
                        r.put("energy",Math.min(cfg("capacity_kwh")*cfg("recharge_target_soc"),n(r,"energy",0)+stored));
                        r.put("grid_kwh",n(r,"grid_kwh",0)+grid);r.put("dock_loss_kwh",n(r,"dock_loss_kwh",0)+grid-stored);
                    }
                    require(n(r,"energy",0)>=-1e-8&&n(r,"energy",0)<=cfg("capacity_kwh")+1e-8,"robot battery bounds");
                }
                clock=next;s.put("clock",clock);
            }
            synchronizeTelemetry(s);
        }
    }
    static Map<String,Object> initialize(Map<?,?> input){
        Map<String,Object> c=m(copy(input.get("config")));
        for(String k:List.of("robots","parking","docks","capacity_kwh","ev_power_kw","dock_power_kw","speed_mps","layout_columns","bay_spacing_m","dock_spacing_m"))require(Double.isFinite(n(c,k,-1))&&n(c,k,0)>0,"invalid robot config "+k);
        for(String k:List.of("robots","parking","docks","layout_columns"))require(n(c,k,0)==Math.rint(n(c,k,0)),"integer robot count/layout required");
        for(String k:List.of("movement_kwh_per_m","connect_seconds","disconnect_seconds","grid_limit_kw"))require(Double.isFinite(n(c,k,-1))&&n(c,k,-1)>=0,"invalid robot config "+k);
        for(String k:List.of("initial_soc","recharge_target_soc","transfer_efficiency","dock_efficiency"))require(n(c,k,0)>0&&n(c,k,0)<=1,"invalid robot config "+k);
        require(n(c,"reserve_soc",-1)>=0&&n(c,"reserve_soc",1)<n(c,"recharge_target_soc",0),"reserve SOC");c.put("service_factor",1.0);c.put("grid_factor",1.0);
        List<Map<String,Object>> robots=new ArrayList<>();for(int i=0;i<(int)n(c,"robots",0);i++)robots.add(record("id",i,"energy",n(c,"capacity_kwh",0)*n(c,"initial_soc",1),"state","IDLE","x",(i%(int)n(c,"docks",1))*n(c,"dock_spacing_m",0),"y",0.0,"due",-1.0,"job","","dock",-1,"remaining_distance",0.0));
        return record("schema","mobile-robot-service-v1","telemetry_schema","robot-telemetry-v1","config",c,"clock",n(input,"at",0),"robots",robots,"jobs",new ArrayList<>(),"events",new ArrayList<>(),"initial_kwh",robots.size()*n(c,"capacity_kwh",0)*n(c,"initial_soc",1),"grid_kwh",0.0,"ev_kwh",0.0,"movement_kwh",0.0,"movement_m",0.0,"transfer_loss_kwh",0.0,"dock_loss_kwh",0.0);
    }
    static Map<String,Object> snapshotState(Map<?,?> input){
        Map<String,Object> state=m(copy(input.get("state")));
        Engine engine=new Engine(state);
        List<Map<String,Object>> activeJobs=new ArrayList<>();
        for(Map<String,Object> j:engine.jobs)if(engine.active(j))activeJobs.add(j);
        state.put("jobs",activeJobs);
        state.put("events",new ArrayList<>());
        int recharging=0;
        for(Map<String,Object> r:engine.robots)if(engine.state(r).equals("RECHARGING"))recharging++;
        List<Double> releaseMinutes=new ArrayList<>(engine.robots.size());
        double eta=engine.cfg("transfer_efficiency"),dockEta=engine.cfg("dock_efficiency"),targetE=engine.cfg("capacity_kwh")*engine.cfg("recharge_target_soc");
        double conn=engine.cfg("connect_seconds"),disc=engine.cfg("disconnect_seconds"),dockKw=engine.cfg("dock_power_kw");
        for(Map<String,Object> r:engine.robots){
            String st=engine.state(r);double remSec=0.0;
            if(st.equals("IDLE"))remSec=0.0;
            else if(st.equals("OUT_OF_SERVICE"))remSec=6e101;
            else if(st.equals("DISCONNECTING"))remSec=Math.max(0.0,n(r,"due",engine.clock)-engine.clock);
            else if(st.equals("CHARGING_EV")||st.equals("CONNECTING")||st.equals("MOVING_TO_EV")||st.equals("ASSIGNED")){
                Map<String,Object> j=engine.job(r);
                double p=j==null?0.0:engine.evPower(r);
                double chgSec=(j!=null&&p>0.0)?n(j,"remaining",0.0)*3600.0/(eta*p):0.0;
                double dueLeft=n(r,"due",-1.0)>engine.clock?n(r,"due",engine.clock)-engine.clock:0.0;
                if(st.equals("CHARGING_EV"))remSec=chgSec+disc;
                else if(st.equals("CONNECTING"))remSec=dueLeft+chgSec+disc;
                else remSec=dueLeft+conn+chgSec+disc;
            }else if(st.equals("RECHARGING")){
                double gr=engine.gridRate(r,Math.max(1,recharging));
                remSec=gr>0.0?Math.max(0.0,targetE-n(r,"energy",0.0))*3600.0/(dockEta*gr):6e101;
            }else if(st.equals("MOVING_TO_DOCK")||st.equals("WAITING_FOR_DOCK")){
                double dueLeft=n(r,"due",-1.0)>engine.clock?n(r,"due",engine.clock)-engine.clock:0.0;
                double gr=Math.min(dockKw,engine.cfg("grid_limit_kw")*engine.cfg("grid_factor")/Math.max(1,recharging+1));
                remSec=gr>0.0?dueLeft+Math.max(0.0,targetE-n(r,"energy",0.0))*3600.0/(dockEta*gr):6e101;
            }
            releaseMinutes.add(remSec>=1e100?1e100:remSec/60.0);
        }
        return record("state",state,"release_minutes",releaseMinutes);
    }
    public static Map<String,Object> robot(Map<?,?> input){
        String action=text(input,"action","advance");if(action.equals("initialize"))return initialize(input);
        if(action.equals("export_telemetry"))return exactTelemetry(input);
        if(action.equals("snapshot_state"))return snapshotState(input);
        if(action.equals("shadow")){
            Map<String,Object> state=m(copy(input.get("state")));Engine engine=new Engine(state);
            double clock0=engine.clock;
            if(input.containsKey("resolutions"))for(Map<String,Object> resolution:rows(input.get("resolutions")))if(text(resolution,"status","").equals("cancelled")){
                for(Map<String,Object> j:engine.jobs)if(!text(j,"token","").isEmpty()&&text(j,"token","").equals(text(resolution,"token","")))j.put("stop",Math.min(n(j,"stop",1e100),Math.max(engine.clock,60*n(resolution,"at",0))));
            }
            Set<String> activeAtStart=new HashSet<>();
            for(Map<String,Object> j:engine.jobs)if(engine.active(j))activeAtStart.add(text(j,"id",""));
            List<String> ids=new ArrayList<>();int index=0;
            for(Map<String,Object> source:rows(input.get("jobs"))){Map<String,Object> j=m(copy(source));String id="forecast:"+(index++);ids.add(id);activeAtStart.add(id);j.put("id",id);j.put("at",engine.clock+60*n(j,"at",0));j.put("stop",engine.clock+60*n(j,"service_until",1e100));engine.add(j);}
            double end=engine.clock+60*n(input,"until_minutes",1e6);engine.advance(end);
            List<Double> waits=new ArrayList<>(),services=new ArrayList<>();double total=0;
            boolean cleared=true;double maxFinish=clock0;
            for(Map<String,Object> j:engine.jobs){double start=n(j,"start",-1),wait=start>=0?Math.max(0,start-n(j,"at",0))/60:Math.max(0,Math.min(end,n(j,"finish",-1)>=0?n(j,"finish",0):end)-n(j,"at",0))/60;
                total+=wait;
                if(activeAtStart.contains(text(j,"id",""))){
                    double fin=n(j,"finish",-1),rem=n(j,"remaining",0);String st=text(j,"status","");
                    if(fin<0||rem>1e-9||st.equals("infeasible"))cleared=false;
                    if(fin>maxFinish)maxFinish=fin;
                }
            }
            double duration=cleared?Math.max(0.0,(maxFinish-clock0)/60.0):Math.max(0.0,(end-clock0)/60.0);
            for(String id:ids)for(Map<String,Object> j:engine.jobs)if(text(j,"id","").equals(id)){
                double start=n(j,"start",-1);waits.add(start>=0?Math.max(0,start-n(j,"at",0))/60:Math.max(0,Math.min(end,n(j,"finish",-1)>=0?n(j,"finish",0):end)-n(j,"at",0))/60);
                services.add(start>=0&&n(j,"finish",-1)>=0?(n(j,"finish",0)-start)/60:60*n(j,"energy",0)/(n(engine.c,"transfer_efficiency",.9)*Math.min(n(engine.c,"ev_power_kw",0),n(j,"max_kw",0))));
            }
            return record("waits",waits,"services",services,"total",total,"cleared",cleared,"duration",duration,"state",state);
        }
        Map<String,Object> state=m(copy(input.get("state")));Engine e=new Engine(state);
        if(input.containsKey("jobs"))for(Map<String,Object> j:rows(input.get("jobs")))e.add(j);
        if(action.equals("cancel")){String id=text(input,"id","");for(Map<String,Object> j:e.jobs)if(text(j,"id","").equals(id)&&e.active(j))j.put("stop",e.clock);}
        if(input.containsKey("service_factor"))e.c.put("service_factor",n(input,"service_factor",1));if(input.containsKey("grid_factor"))e.c.put("grid_factor",n(input,"grid_factor",1));
        e.advance(n(input,"until",e.clock));return state;
    }
}
