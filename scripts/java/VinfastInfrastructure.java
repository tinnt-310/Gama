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

    /**
     * Exact Incremental Shadow DES for Mobile Robot counterfactual pairs (M4).
     * Shared-prefix fork at probe arrival + Exact Zero-Externality Skip +
     * Exact Post-Last-Start Early Termination + Primitive typed state arrays.
     * Guaranteed parity with robot(action="shadow"): max_diff <= 1e-9 min.
     */
    public static Map<String,Object> shadowPair(Map<?,?> robotState, List<?> baseJobs, Map<String,Object> probe, List<?> resolutions, double untilMinutes){
        return IncrementalShadow.runPair(robotState, baseJobs, probe, resolutions, untilMinutes);
    }

    private static final class IncrementalShadow {
        static final int ST_IDLE=0,ST_ASSIGNED=1,ST_MOVING_TO_EV=2,ST_CONNECTING=3,ST_CHARGING_EV=4,
            ST_DISCONNECTING=5,ST_MOVING_TO_DOCK=6,ST_WAITING_FOR_DOCK=7,ST_RECHARGING=8,ST_OUT_OF_SERVICE=9;
        static final int JS_PENDING=0,JS_WAITING=1,JS_ASSIGNED=2,JS_CHARGING=3,JS_COMPLETED=4,JS_CANCELLED=5,JS_INFEASIBLE=6;
        static int parseR(String s){if(s==null)return ST_IDLE;switch(s){case "IDLE":return ST_IDLE;case "ASSIGNED":return ST_ASSIGNED;case "MOVING_TO_EV":return ST_MOVING_TO_EV;case "CONNECTING":return ST_CONNECTING;case "CHARGING_EV":return ST_CHARGING_EV;case "DISCONNECTING":return ST_DISCONNECTING;case "MOVING_TO_DOCK":return ST_MOVING_TO_DOCK;case "WAITING_FOR_DOCK":return ST_WAITING_FOR_DOCK;case "RECHARGING":return ST_RECHARGING;case "OUT_OF_SERVICE":return ST_OUT_OF_SERVICE;default:return ST_IDLE;}}
        static int parseJ(String s){if(s==null)return JS_PENDING;switch(s){case "pending":return JS_PENDING;case "waiting":return JS_WAITING;case "assigned":return JS_ASSIGNED;case "charging":return JS_CHARGING;case "completed":return JS_COMPLETED;case "cancelled":return JS_CANCELLED;case "infeasible":return JS_INFEASIBLE;default:return JS_PENDING;}}
        static boolean isActive(int st){return st!=JS_COMPLETED && st!=JS_CANCELLED && st!=JS_INFEASIBLE;}

        static final class Cfg {
            final int nRobots,nParking,nDocks,cols;
            final double bayOx,bayOy,baySp,dockSp,capKwh,evKw,dockKw,gridLim,sf,gf,speed,moveKwhM,connS,discS,tEff,dEff,reserveE,targetE;
            final double[] dockX;
            Cfg(Map<?,?> c){
                nRobots=(int)n(c,"robots",0);nParking=(int)n(c,"parking",0);nDocks=(int)n(c,"docks",0);cols=(int)n(c,"layout_columns",1);
                bayOx=n(c,"bay_origin_x_m",0);bayOy=n(c,"bay_origin_y_m",0);baySp=n(c,"bay_spacing_m",1);dockSp=n(c,"dock_spacing_m",1);
                capKwh=n(c,"capacity_kwh",200);evKw=n(c,"ev_power_kw",66.67);dockKw=n(c,"dock_power_kw",120);gridLim=n(c,"grid_limit_kw",0);
                sf=n(c,"service_factor",1.0);gf=n(c,"grid_factor",1.0);speed=n(c,"speed_mps",0.5);moveKwhM=n(c,"movement_kwh_per_m",0.0001);
                connS=n(c,"connect_seconds",60);discS=n(c,"disconnect_seconds",60);tEff=n(c,"transfer_efficiency",0.9);dEff=n(c,"dock_efficiency",0.9);
                reserveE=capKwh*n(c,"reserve_soc",0.1);targetE=capKwh*n(c,"recharge_target_soc",1.0);
                dockX=new double[nDocks];for(int d=0;d<nDocks;d++)dockX[d]=d*dockSp;
            }
            double bayX(int i){return bayOx+(i%cols)*baySp;}
            double bayY(int i){return bayOy+(i/cols)*baySp;}
            double dist(double x1,double y1,double x2,double y2){return Math.abs(x1-x2)+Math.abs(y1-y2);}
            int nearestDock(double x,double y){int b=0;double bd=Double.POSITIVE_INFINITY;for(int d=0;d<nDocks;d++){double dd=Math.abs(x-dockX[d])+Math.abs(y);if(dd<bd){bd=dd;b=d;}}return b;}
            double returnEnergy(double x,double y){int d=nearestDock(x,y);return (Math.abs(x-dockX[d])+Math.abs(y)+(nDocks-1)*dockSp)*moveKwhM;}
        }

        static final class State {
            final Cfg cfg;double clock;final int R;int J;
            final int[] rState,rJob,rDock,jStatus,jTerminal,jParking,jRobot,waitingRobots;
            final double[] rEnergy,rX,rY,rTx,rTy,rRemDist,rDue,rWaitSince,jAt,jAtRel,jEnergy,jRemaining,jMaxKw,jStop,jStart,jFinish;
            int[] arrivalOrder;final boolean[] occupiedParking,busyDocks;long iterations=0;

            State(Map<?,?> rs,List<?> extraJobs,List<?> resolutions){
                cfg=new Cfg((Map<?,?>)rs.get("config"));clock=n(rs,"clock",0);
                List<?> rList=(List<?>)rs.get("robots"),jList=(List<?>)rs.get("jobs");
                R=rList.size();int baseJ=jList.size();J=baseJ+extraJobs.size();
                rState=new int[R];rJob=new int[R];rDock=new int[R];
                rEnergy=new double[R];rX=new double[R];rY=new double[R];rTx=new double[R];rTy=new double[R];rRemDist=new double[R];rDue=new double[R];rWaitSince=new double[R];
                jStatus=new int[J];jTerminal=new int[J];jParking=new int[J];jRobot=new int[J];
                jAt=new double[J];jAtRel=new double[J];jEnergy=new double[J];jRemaining=new double[J];jMaxKw=new double[J];jStop=new double[J];jStart=new double[J];jFinish=new double[J];
                Map<String,Integer> idIdx=new HashMap<>(Math.max(16,baseJ*2));
                Map<String,Double> canc=null;
                if(resolutions!=null&&!resolutions.isEmpty()){
                    for(Object o:resolutions){Map<?,?> res=(Map<?,?>)o;if("cancelled".equals(text(res,"status",""))){
                        String tok=text(res,"token","");if(!tok.isEmpty()){if(canc==null)canc=new HashMap<>();canc.merge(tok,Math.max(clock,60.0*n(res,"at",0)),Math::min);}}}
                }
                for(int i=0;i<baseJ;i++){
                    Map<?,?> jm=(Map<?,?>)jList.get(i);idIdx.put(text(jm,"id",""),i);
                    jStatus[i]=parseJ(text(jm,"status","pending"));jTerminal[i]="cancelled".equals(text(jm,"terminal",""))?JS_CANCELLED:JS_COMPLETED;
                    jParking[i]=(int)n(jm,"parking",-1);jRobot[i]=(int)n(jm,"robot",-1);
                    jAt[i]=n(jm,"at",0);jAtRel[i]=-1e100;jEnergy[i]=n(jm,"energy",0);jRemaining[i]=n(jm,"remaining",0);jMaxKw[i]=n(jm,"max_kw",0);
                    double stp=n(jm,"stop",1e100);if(canc!=null){Double cAt=canc.get(text(jm,"token",""));if(cAt!=null)stp=Math.min(stp,cAt);}
                    jStop[i]=stp;jStart[i]=n(jm,"start",-1.0);jFinish[i]=n(jm,"finish",-1.0);
                }
                for(int k=0;k<extraJobs.size();k++){
                    int i=baseJ+k;Map<?,?> src=(Map<?,?>)extraJobs.get(k);
                    jStatus[i]=JS_PENDING;jTerminal[i]=JS_COMPLETED;jParking[i]=-1;jRobot[i]=-1;
                    double relAt=n(src,"at",0);jAt[i]=clock+60.0*relAt;jAtRel[i]=relAt;double e=n(src,"energy",0);jEnergy[i]=e;jRemaining[i]=e;jMaxKw[i]=n(src,"max_kw",0);
                    jStop[i]=clock+60.0*n(src,"service_until",1e100);jStart[i]=-1.0;jFinish[i]=-1.0;
                }
                for(int i=0;i<R;i++){
                    Map<?,?> rm=(Map<?,?>)rList.get(i);rState[i]=parseR(text(rm,"state","IDLE"));
                    String jid=text(rm,"job","");rJob[i]=jid.isEmpty()?-1:idIdx.getOrDefault(jid,-1);
                    rDock[i]=(int)n(rm,"dock",-1);rEnergy[i]=n(rm,"energy",0);rX[i]=n(rm,"x",0);rY[i]=n(rm,"y",0);
                    rTx[i]=n(rm,"tx",rX[i]);rTy[i]=n(rm,"ty",rY[i]);rRemDist[i]=n(rm,"remaining_distance",0);rDue[i]=n(rm,"due",-1.0);rWaitSince[i]=n(rm,"wait_since",0.0);
                }
                occupiedParking=new boolean[cfg.nParking];busyDocks=new boolean[cfg.nDocks];waitingRobots=new int[R];
                Integer[] tmp=new Integer[J];for(int i=0;i<J;i++)tmp[i]=i;
                Arrays.sort(tmp,(a,b)->{int c=Double.compare(jAt[a],jAt[b]);return c!=0?c:Double.compare(jAtRel[a],jAtRel[b]);});
                arrivalOrder=new int[J];for(int i=0;i<J;i++)arrivalOrder[i]=tmp[i];
            }

            State(State src,double probeAtSec,double probeAtRelMin,double probeEnergy,double probeMaxKw,double probeStopSec){
                cfg=src.cfg;clock=src.clock;R=src.R;J=src.J+1;
                rState=src.rState.clone();rJob=src.rJob.clone();rDock=src.rDock.clone();
                rEnergy=src.rEnergy.clone();rX=src.rX.clone();rY=src.rY.clone();rTx=src.rTx.clone();rTy=src.rTy.clone();rRemDist=src.rRemDist.clone();rDue=src.rDue.clone();rWaitSince=src.rWaitSince.clone();
                jStatus=new int[J];jTerminal=new int[J];jParking=new int[J];jRobot=new int[J];
                jAt=new double[J];jAtRel=new double[J];jEnergy=new double[J];jRemaining=new double[J];jMaxKw=new double[J];jStop=new double[J];jStart=new double[J];jFinish=new double[J];
                System.arraycopy(src.jStatus,0,jStatus,0,src.J);System.arraycopy(src.jTerminal,0,jTerminal,0,src.J);
                System.arraycopy(src.jParking,0,jParking,0,src.J);System.arraycopy(src.jRobot,0,jRobot,0,src.J);
                System.arraycopy(src.jAt,0,jAt,0,src.J);System.arraycopy(src.jAtRel,0,jAtRel,0,src.J);System.arraycopy(src.jEnergy,0,jEnergy,0,src.J);
                System.arraycopy(src.jRemaining,0,jRemaining,0,src.J);System.arraycopy(src.jMaxKw,0,jMaxKw,0,src.J);
                System.arraycopy(src.jStop,0,jStop,0,src.J);System.arraycopy(src.jStart,0,jStart,0,src.J);System.arraycopy(src.jFinish,0,jFinish,0,src.J);
                int p=src.J;jStatus[p]=JS_PENDING;jTerminal[p]=JS_COMPLETED;jParking[p]=-1;jRobot[p]=-1;
                jAt[p]=probeAtSec;jAtRel[p]=probeAtRelMin;jEnergy[p]=probeEnergy;jRemaining[p]=probeEnergy;jMaxKw[p]=probeMaxKw;jStop[p]=probeStopSec;jStart[p]=-1.0;jFinish[p]=-1.0;
                occupiedParking=new boolean[cfg.nParking];busyDocks=new boolean[cfg.nDocks];waitingRobots=new int[R];
                arrivalOrder=new int[J];boolean ins=false;int k=0;
                for(int i=0;i<src.J;i++){int idx=src.arrivalOrder[i];if(!ins&&(probeAtSec<jAt[idx]||(probeAtSec==jAt[idx]&&probeAtRelMin<jAtRel[idx]))){arrivalOrder[k++]=p;ins=true;}arrivalOrder[k++]=idx;}
                if(!ins)arrivalOrder[k]=p;
            }

            void move(int r,double tx,double ty,int phase){double d=cfg.dist(rX[r],rY[r],tx,ty);rTx[r]=tx;rTy[r]=ty;rRemDist[r]=d;rState[r]=phase;rDue[r]=boundary(clock,d/cfg.speed);}
            void replenish(int r){if(rEnergy[r]+1e-10<cfg.returnEnergy(rX[r],rY[r])){rState[r]=ST_OUT_OF_SERVICE;return;}int d=cfg.nearestDock(rX[r],rY[r]);rDock[r]=-1;move(r,cfg.dockX[d],0.0,ST_MOVING_TO_DOCK);}
            void release(int j,int r,int status){jStatus[j]=status;jFinish[j]=clock;jParking[j]=-1;if(r>=0){rJob[r]=-1;rState[r]=ST_IDLE;rDue[r]=-1.0;}}
            double evPower(int r){return cfg.sf*Math.min(cfg.evKw,jMaxKw[rJob[r]]);}
            double gridRate(int rech){return rech==0?0.0:Math.min(cfg.dockKw,cfg.gridLim*cfg.gf/rech);}

            boolean settle(){
                boolean changed=false;
                for(int j=0;j<J;j++)if(isActive(jStatus[j])&&jStop[j]<=clock){
                    int ow=-1;for(int r=0;r<R;r++)if(rJob[r]==j){ow=r;break;}
                    if(ow<0){release(j,-1,JS_CANCELLED);changed=true;}
                    else if(rState[ow]!=ST_DISCONNECTING){jTerminal[j]=JS_CANCELLED;rState[ow]=ST_DISCONNECTING;rDue[ow]=clock+cfg.discS;changed=true;}
                }
                for(int r=0;r<R;r++){double due=rDue[r];if(due<0.0||due>clock)continue;int j=rJob[r];
                    switch(rState[r]){
                        case ST_MOVING_TO_EV:rState[r]=ST_CONNECTING;rDue[r]=clock+cfg.connS;changed=true;break;
                        case ST_CONNECTING:rState[r]=ST_CHARGING_EV;rDue[r]=-1.0;jStatus[j]=JS_CHARGING;jStart[j]=clock;changed=true;break;
                        case ST_CHARGING_EV:if(jRemaining[j]==0.0){rState[r]=ST_DISCONNECTING;rDue[r]=clock+cfg.discS;changed=true;}break;
                        case ST_DISCONNECTING:release(j,r,jTerminal[j]);changed=true;break;
                        case ST_MOVING_TO_DOCK:rState[r]=rDock[r]>=0?ST_RECHARGING:ST_WAITING_FOR_DOCK;rWaitSince[r]=clock;rDue[r]=-1.0;changed=true;break;
                        case ST_RECHARGING:if(rEnergy[r]>=cfg.targetE-1e-10){rState[r]=ST_IDLE;rDock[r]=-1;rDue[r]=-1.0;changed=true;}break;
                        default:break;
                    }
                }
                for(int r=0;r<R;r++)if(rState[r]==ST_CHARGING_EV&&jRemaining[rJob[r]]==0.0){rState[r]=ST_DISCONNECTING;rDue[r]=clock+cfg.discS;changed=true;}
                for(int r=0;r<R;r++)if(rState[r]==ST_RECHARGING&&rEnergy[r]>=cfg.targetE){rState[r]=ST_IDLE;rDock[r]=-1;rDue[r]=-1.0;changed=true;}
                Arrays.fill(occupiedParking,false);int occ=0;for(int j=0;j<J;j++){int p=jParking[j];if(p>=0){occupiedParking[p]=true;occ++;}}
                for(int k=0;k<J;k++){int j=arrivalOrder[k];if(jStatus[j]==JS_PENDING&&jAt[j]<=clock){if(occ>=cfg.nParking)break;int sl=0;while(occupiedParking[sl])sl++;occupiedParking[sl]=true;occ++;jParking[j]=sl;jStatus[j]=JS_WAITING;changed=true;}}
                for(int k=0;k<J;k++){int j=arrivalOrder[k];if(jStatus[j]==JS_WAITING){
                    double px=cfg.bayX(jParking[j]),py=cfg.bayY(jParking[j]),outE=jRemaining[j]/cfg.tEff,bfd=Double.POSITIVE_INFINITY;
                    for(int d=0;d<cfg.nDocks;d++){double dd=(Math.abs(cfg.dockX[d]-px)+Math.abs(py))*cfg.moveKwhM;if(dd<bfd)bfd=dd;}
                    double att=cfg.targetE;if(cfg.gridLim==0.0){att=0.0;for(int r=0;r<R;r++)if(rEnergy[r]>att)att=rEnergy[r];}
                    double retE=cfg.returnEnergy(px,py);if(outE+retE+bfd+cfg.reserveE>att+1e-10){release(j,-1,JS_INFEASIBLE);changed=true;continue;}
                    int ch=-1;for(int r=0;r<R;r++)if(rState[r]==ST_IDLE){double need=outE+retE+cfg.reserveE+cfg.dist(rX[r],rY[r],px,py)*cfg.moveKwhM;if(rEnergy[r]+1e-10>=need){ch=r;break;}if(rEnergy[r]<cfg.targetE-1e-10){replenish(r);changed=true;}}
                    if(ch<0)break;rState[ch]=ST_ASSIGNED;rJob[ch]=j;jRobot[j]=ch;jStatus[j]=JS_ASSIGNED;move(ch,px,py,ST_MOVING_TO_EV);changed=true;
                }}
                for(int r=0;r<R;r++)if(rState[r]==ST_IDLE&&rEnergy[r]<cfg.reserveE+cfg.returnEnergy(rX[r],rY[r])+1e-10){replenish(r);changed=true;}
                int wc=0;for(int r=0;r<R;r++)if(rState[r]==ST_WAITING_FOR_DOCK)waitingRobots[wc++]=r;
                for(int i=1;i<wc;i++){int kr=waitingRobots[i];double kw=rWaitSince[kr];int mm=i-1;while(mm>=0&&rWaitSince[waitingRobots[mm]]>kw){waitingRobots[mm+1]=waitingRobots[mm];mm--;}waitingRobots[mm+1]=kr;}
                Arrays.fill(busyDocks,false);for(int r=0;r<R;r++)if(rDock[r]>=0)busyDocks[rDock[r]]=true;
                for(int wi=0;wi<wc;wi++){int r=waitingRobots[wi],ch=-1;double best=Double.POSITIVE_INFINITY;
                    for(int d=0;d<cfg.nDocks;d++)if(!busyDocks[d]){double dd=Math.abs(rX[r]-cfg.dockX[d])+Math.abs(rY[r]);if(dd<best){best=dd;ch=d;}}
                    if(ch<0)break;if(best>0.0){rDock[r]=ch;busyDocks[ch]=true;move(r,cfg.dockX[ch],0.0,ST_MOVING_TO_DOCK);rWaitSince[r]=clock;changed=true;continue;}
                    rDock[r]=ch;rState[r]=ST_RECHARGING;rDue[r]=-1.0;busyDocks[ch]=true;changed=true;
                }
                return changed;
            }

            boolean allDone(int reqFin){
                for(int j=0;j<J;j++){if(j==reqFin){if(isActive(jStatus[j]))return false;}else{if(jStart[j]<0.0&&isActive(jStatus[j]))return false;}}
                return true;
            }

            void advance(double untilSec,int reqFin){
                for(;;){
                    require(++iterations<1000000,"incremental robot state failed to make progress");
                    if(reqFin==-2&&clock>=untilSec)break;
                    if(settle())continue;
                    if(clock>=untilSec)break;
                    if(reqFin!=-2&&allDone(reqFin))break;
                    double next=untilSec;int rech=0;for(int r=0;r<R;r++)if(rState[r]==ST_RECHARGING)rech++;
                    for(int j=0;j<J;j++)if(isActive(jStatus[j])){if(jAt[j]>clock&&jAt[j]<next)next=jAt[j];if(jStop[j]>clock&&jStop[j]<next)next=jStop[j];}
                    for(int r=0;r<R;r++){int st=rState[r];if(rDue[r]>clock&&rDue[r]<next)next=rDue[r];
                        if(st==ST_CHARGING_EV){double p=evPower(r);if(p>0.0){double b=boundary(clock,jRemaining[rJob[r]]*3600.0/(cfg.tEff*p));if(b<next)next=b;}}
                        else if(st==ST_RECHARGING){double gr=gridRate(rech);if(gr>0.0){double b=boundary(clock,(cfg.targetE-rEnergy[r])*3600.0/(cfg.dEff*gr));if(b<next)next=b;}}}
                    if(next<=clock)next=Math.nextUp(clock);double dt=next-clock;
                    for(int r=0;r<R;r++){int st=rState[r];
                        if(st==ST_MOVING_TO_EV||st==ST_MOVING_TO_DOCK){
                            double rem=rRemDist[r],d=Math.min(rem,cfg.speed*dt),left=d,dx=Math.min(Math.abs(rTx[r]-rX[r]),left);
                            rX[r]+=Math.signum(rTx[r]-rX[r])*dx;left-=dx;rY[r]+=Math.signum(rTy[r]-rY[r])*left;
                            rRemDist[r]=Math.max(0.0,rem-d);rEnergy[r]-=d*cfg.moveKwhM;
                        }else if(st==ST_CHARGING_EV){
                            int j=rJob[r];double e=Math.min(jRemaining[j],cfg.tEff*evPower(r)*dt/3600.0);
                            jRemaining[j]=Math.max(0.0,jRemaining[j]-e);rEnergy[r]-=e/cfg.tEff;
                        }else if(st==ST_RECHARGING){
                            double gr=gridRate(rech),grid=Math.min(gr*dt/3600.0,(cfg.targetE-rEnergy[r])/cfg.dEff);
                            rEnergy[r]=Math.min(cfg.targetE,rEnergy[r]+cfg.dEff*grid);
                        }
                    }
                    clock=next;
                }
            }

            double totalWaitMin(double endSec){
                double tot=0.0;for(int j=0;j<J;j++){double s=jStart[j];if(s>=0.0)tot+=Math.max(0.0,s-jAt[j])/60.0;else{double f=jFinish[j];tot+=Math.max(0.0,Math.min(endSec,f>=0.0?f:endSec)-jAt[j])/60.0;}}
                return tot;
            }
        }

        static Map<String,Object> runPair(Map<?,?> robotState,List<?> baseJobs,Map<String,Object> probe,List<?> resolutions,double untilMin){
            State shared=new State(robotState,baseJobs,resolutions);
            double clock0=shared.clock,endSec=clock0+60.0*untilMin,pAtRel=n(probe,"at",0),pAt=clock0+60.0*pAtRel,pEn=n(probe,"energy",0),pKw=n(probe,"max_kw",0),pStp=clock0+60.0*n(probe,"service_until",1e100);
            if(pAt>shared.clock)shared.advance(Math.min(pAt,endSec),-2);
            boolean allOtherStarted=true;for(int j=0;j<shared.J;j++)if(shared.jStart[j]<0.0&&isActive(shared.jStatus[j])){allOtherStarted=false;break;}
            State ins=new State(shared,pAt,pAtRel,pEn,pKw,pStp);int pIdx=ins.J-1;
            if(allOtherStarted){
                double bt=shared.totalWaitMin(endSec);ins.advance(endSec,pIdx);
                double ps=ins.jStart[pIdx],pf=ins.jFinish[pIdx];
                double pw=ps>=0.0?Math.max(0.0,ps-ins.jAt[pIdx])/60.0:Math.max(0.0,Math.min(endSec,pf>=0.0?pf:endSec)-ins.jAt[pIdx])/60.0;
                double psvc=(ps>=0.0&&pf>=0.0)?(pf-ps)/60.0:60.0*pEn/(ins.cfg.tEff*Math.min(ins.cfg.evKw,pKw));
                return record("probe_wait",pw,"probe_service",psvc,"externality",0.0,"baseline_total",bt,"inserted_total",bt+pw);
            }
            shared.advance(endSec,-1);ins.advance(endSec,pIdx);
            double bt=shared.totalWaitMin(endSec),it=ins.totalWaitMin(endSec);
            double ps=ins.jStart[pIdx],pf=ins.jFinish[pIdx];
            double pw=ps>=0.0?Math.max(0.0,ps-ins.jAt[pIdx])/60.0:Math.max(0.0,Math.min(endSec,pf>=0.0?pf:endSec)-ins.jAt[pIdx])/60.0;
            double psvc=(ps>=0.0&&pf>=0.0)?(pf-ps)/60.0:60.0*pEn/(ins.cfg.tEff*Math.min(ins.cfg.evKw,pKw));
            return record("probe_wait",pw,"probe_service",psvc,"externality",it-pw-bt,"baseline_total",bt,"inserted_total",it);
        }
    }
}
