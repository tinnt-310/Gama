package evstation.ranrkernel;

import java.util.*;
import msi.gama.runtime.IScope;
import msi.gama.util.*;
import msi.gaml.types.*;
import msi.gama.precompiler.GamlAnnotations.operator;
import msi.gaml.operators.Containers;

/** Experimental GAMA operator. It is not an independent simulator or fitness evaluator. */
public final class RanrKernel {
    /** Correct road-boundary time accounting in the installed GAMA 1.9.3 driver.
     * Geometry, lane selection and IDM acceleration remain native. The installed
     * segment walker subtracts only its final segment from the road time budget,
     * and updates speed using the whole world step instead of the remaining time.
     */
    private static final class PhysicalDriving extends NativeRoadDriving {
        private double distanceBudget=Double.POSITIVE_INFINITY;
        PhysicalDriving() { super(); }
        PhysicalDriving(double seconds,double metres,double begin) { super(seconds,begin); distanceBudget=metres; }
        // Re-evaluate the same native IDM equation during a long road interval.
        // Ballistic integration across an entire coarse tick can pass the leader
        // before IDM has another opportunity to brake. Geometry, road occupancy,
        // lane choice, and crossing actions remain native GAMA operations.
        @Override public double moveAcrossSegments(IScope scope, double acceleration, double seconds, int lane) {
            var vehicle=scope.getAgent();
            double remaining=seconds;
            double initialRemaining=getDistanceToCurrentTarget(vehicle);
            double initialGap=getLeadingDistance(vehicle);
            double leaderSpeed=getLeadingSpeed(vehicle);
            boolean first=true;
            // MOBIL uses this sentinel for an already overlapping lane. Preserve
            // its stop, rather than inventing a way to move an invalid state.
            if(acceleration==-Double.MAX_VALUE) {
                super.moveAcrossSegments(scope,acceleration,seconds,lane);
                setSpeed(vehicle,0.0);
                return 0.0;
            }
            while(remaining>1e-12) {
                if(!first) {
                    double gap=initialGap-(initialRemaining-getDistanceToCurrentTarget(vehicle));
                    // This is the IDM equation in the registered GAMA 1.9.3
                    // traffic bundle, in the same evaluation order. The native
                    // leader remains stationary in agent scheduling during this
                    // call; its recorded speed enters the relative-speed term.
                    double speed=getSpeed(vehicle);
                    double maximumAcceleration=getMaxAcceleration(vehicle);
                    double desiredSpeed=Math.min(getMaxSpeed(vehicle),getSpeedCoeff(vehicle)*
                        simtools.gaml.extensions.traffic.driving.RoadSkill.getMaxSpeed(getCurrentRoad(vehicle)));
                    double desiredGap=getMinSafetyDistance(vehicle)+Math.max(0.0,
                        speed*getTimeHeadway(vehicle)+speed*(speed-leaderSpeed)/2.0/
                        Math.sqrt(maximumAcceleration*getMaxDeceleration(vehicle)));
                    acceleration=maximumAcceleration*(1.0-Math.pow(speed/desiredSpeed,getDeltaIDM(vehicle))-
                        Math.pow(desiredGap/gap,2.0));
                    setLeadingDistance(vehicle,gap);
                }
                first=false;
                if(distanceBudget<=1e-10) { setSpeed(vehicle,0.0); return 0.0; }
                double interval=Math.min(1.0,remaining);
                // Native lane selection can admit a positive but small gap.
                // A single ballistic second may still consume that entire gap
                // before IDM is re-evaluated (the full-fleet counterexample
                // closes .914127m into a .893806m gap). The leader is stationary
                // during this sequential native call. Bound each integration
                // slice by half the observed free gap, using a conservative
                // upper bound on displacement, then re-evaluate the SAME IDM
                // equation above. No position clamp, teleport, or RNG draw.
                double gap=initialGap-(initialRemaining-getDistanceToCurrentTarget(vehicle));
                if(Double.isFinite(gap) && gap>0.0) {
                    double speed=getSpeed(vehicle),positiveAcceleration=Math.max(0.0,acceleration);
                    double root=Math.sqrt(speed*speed+positiveAcceleration*gap);
                    double denominator=speed+root;
                    if(denominator>0.0) interval=Math.min(interval,gap/denominator);
                }
                // Desired speed is not a hard displacement cap under IDM.
                // Limit elapsed native motion to the distance the battery funds.
                double v=getSpeed(vehicle);
                double used=acceleration<0.0 ? Math.min(interval,v/(-acceleration)) : interval;
                double proposed=Math.max(0.0,v*used+0.5*acceleration*used*used);
                if(proposed>distanceBudget) {
                    double root=Math.sqrt(Math.max(0.0,v*v+2.0*acceleration*distanceBudget));
                    double denom=v+root;
                    interval=denom>0.0 ? Math.min(interval,2.0*distanceBudget/denom) : 0.0;
                }
                if(interval<=0.0) { setSpeed(vehicle,0.0); return 0.0; }
                double before=getDistanceToCurrentTarget(vehicle);
                double initialSpeed=getSpeed(vehicle);
                super.moveAcrossSegments(scope,acceleration,interval,lane);
                double after=getDistanceToCurrentTarget(vehicle);
                double distance=Math.max(0.0,before-after);
                if(Double.isFinite(distanceBudget)) distanceBudget=Math.max(0.0,distanceBudget-distance);
                boolean reached=after<=0.0;
                double elapsed=interval;
                if(reached) {
                    double discriminant=Math.max(0.0,initialSpeed*initialSpeed+2.0*acceleration*distance);
                    double denominator=initialSpeed+Math.sqrt(discriminant);
                    elapsed=distance==0.0 ? 0.0 : (denominator>0.0 ? 2.0*distance/denominator : interval);
                    elapsed=Math.min(interval,Math.max(0.0,elapsed));
                }
                setSpeed(vehicle,Math.max(0.0,initialSpeed+acceleration*elapsed));
                remaining=Math.max(0.0,remaining-elapsed);
                if(distanceBudget<=1e-10) { setSpeed(vehicle,0.0); return 0.0; }
                if(reached) return remaining;
            }
            return 0.0;
        }
    }

    public static Boolean drive(IScope scope, msi.gama.metamodel.agent.IAgent vehicle) {
        if(vehicle!=scope.getAgent()) throw new IllegalArgumentException("Native driving must execute in the vehicle scope");
        return new PhysicalDriving().primDrive(scope);
    }

    /** Research API: an explicit physical interval, without changing the world clock. */
    public static Boolean driveFor(IScope scope,IMap<String,Object> payload) {
        var vehicle=(msi.gama.metamodel.agent.IAgent)payload.get("vehicle");
        if(vehicle!=scope.getAgent()) throw new IllegalArgumentException("Vehicle scope required");
        double seconds=((Number)payload.get("seconds")).doubleValue();
        double metres=payload.containsKey("distance_budget_metres")
            ? ((Number)payload.get("distance_budget_metres")).doubleValue() : Double.POSITIVE_INFINITY;
        if(Double.isNaN(metres)||metres<0.0) throw new IllegalArgumentException("Invalid native distance budget");
        double begin=((Number)payload.get("physical_begin_seconds")).doubleValue();
        try { return new PhysicalDriving(seconds,metres,begin).primDrive(scope); }
        catch(IllegalArgumentException error) { throw msi.gama.runtime.exceptions.GamaRuntimeException.error(error.getMessage(),scope); }
    }

    public static IMap<String,Object> clockState(IScope scope,msi.gama.metamodel.agent.IAgent vehicle) {
        return record(Map.of("rng_usage",scope.getRandom().getUsage(),
            "last_change",vehicle.getAttribute(NativeMobil.LAST_CHANGE),
            "last_clock",vehicle.getAttribute(NativeMobil.LAST_CLOCK),
            "lane_changes",vehicle.getAttribute(NativeMobil.CHANGES),
            "elapsed",NativeRoadDriving.getTimeSinceLC(vehicle)));
    }
    private static IMap<String,Object> record(Map<?,?> source) {
        IMap<String,Object> result=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);
        for(var entry:source.entrySet())result.put(String.valueOf(entry.getKey()),entry.getValue());
        return result;
    }
    private static Map<?,?> map(Object value) { return (Map<?,?>)value; }
    private static List<?> values(Object value) { return (List<?>)value; }
    private static int integer(Object value) { return ((Number)value).intValue(); }
    private static double number(Object value) { return ((Number)value).doubleValue(); }
    private static double get(Map<?,?> map, String key, double fallback) {
        return map.containsKey(key) ? number(map.get(key)) : fallback;
    }
    private static double[] array(Object value) {
        List<?> values=(List<?>)value;
        double[] result=new double[values.size()];
        for(int i=0;i<result.length;i++) result[i]=number(values.get(i));
        return result;
    }
    private static IList<Double> list(double[] values) {
        return GamaListFactory.createWithoutCasting(Types.FLOAT, values);
    }
    private static double sum(IScope scope,double[] values) {return number(Containers.sum(scope,list(values)));}
    private static double mean(IScope scope,double[] values) {return number(Containers.opMean(scope,list(values)));}
    private static double quantile(double[] values,double probability) {
        double[] ordered=values.clone();Arrays.sort(ordered);double position=probability*(ordered.length-1);
        int lo=(int)Math.floor(position),hi=(int)Math.ceil(position);
        return ordered[lo]+(position-lo)*(ordered[hi]-ordered[lo]);
    }
    /** Per-estimate immutable inputs; never shared across requests or simulations. */
    private static final class ContextMemo {
        final IdentityHashMap<Object,PreparedContext> rows=new IdentityHashMap<>();
        final Map<?,?> priors;final double defer,comply;
        ContextMemo(Map<?,?> priors,double defer,double comply) {this.priors=priors;this.defer=defer;this.comply=comply;}
        PreparedContext get(Map<?,?> row) {
            PreparedContext result=rows.get(row);
            if(result==null) {result=new PreparedContext(row);rows.put(row,result);}
            return result;
        }
        final class PreparedContext {
            final Map<?,?> row;final double[] travel,base;final double[][] masses;final String context;
            PreparedContext(Map<?,?> row) {
                this.row=row;travel=array(row.get("travel"));base=base(travel);masses=new double[travel.length+1][];
                context=row.containsKey("context")?String.valueOf(row.get("context")):"default";
            }
            double[] mass(int offer) {
                int slot=offer+1;
                if(masses[slot]==null)masses[slot]=RanrKernel.mass(travel,offer,context,priors,defer,comply);
                return masses[slot];
            }
        }
    }
    /** Six-field mutable Map with full Map semantics and insertion order.
     * Common paths avoid six hash nodes per future event. Unusual mutations
     * promote to a LinkedHashMap rather than changing the public GAMA contract.
     */
    private static final class ArrivalMap extends AbstractMap<String,Object> {
        static final String[] KEYS={"sid","at","energy","max_kw","service_until","probe"};
        final Object[] fields;Map<String,Object> promoted;
        ArrivalMap(Object sid,double at,Object energy,Object maxKw,double until) {
            fields=new Object[]{sid,at,energy,maxKw,until,false};
        }
        private int index(Object key) {for(int i=0;i<KEYS.length;i++)if(KEYS[i].equals(key))return i;return -1;}
        private Map<String,Object> promote() {
            if(promoted==null) {promoted=new LinkedHashMap<>();for(int i=0;i<KEYS.length;i++)promoted.put(KEYS[i],fields[i]);}
            return promoted;
        }
        @Override public int size(){return promoted==null?6:promoted.size();}
        @Override public boolean containsKey(Object key){return promoted==null?index(key)>=0:promoted.containsKey(key);}
        @Override public Object get(Object key){int i=index(key);return promoted==null?(i<0?null:fields[i]):promoted.get(key);}
        @Override public Object put(String key,Object value) {
            if(promoted!=null)return promoted.put(key,value);
            int i=index(key);if(i<0)return promote().put(key,value);
            Object old=fields[i];fields[i]=value;return old;
        }
        @Override public Object remove(Object key){return promote().remove(key);}
        @Override public void clear(){promote().clear();}
        @Override public Set<Entry<String,Object>> entrySet() {
            if(promoted!=null)return promoted.entrySet();
            return new AbstractSet<>() {
                public int size(){return ArrivalMap.this.size();}
                public Iterator<Entry<String,Object>> iterator() {
                    return new Iterator<>() {
                        int cursor=0;String last=null;
                        public boolean hasNext(){return cursor<KEYS.length;}
                        public Entry<String,Object> next() {
                            if(!hasNext())throw new NoSuchElementException();
                            final String key=KEYS[cursor++];last=key;
                            return new SimpleEntry<>(key,ArrivalMap.this.get(key)) {
                                @Override public Object setValue(Object value) {
                                    Object old=ArrivalMap.this.put(key,value);super.setValue(value);return old;
                                }
                            };
                        }
                        public void remove(){if(last==null)throw new IllegalStateException();ArrivalMap.this.remove(last);last=null;}
                    };
                }
            };
        }
    }
    /** Input indices preserve the original FIFO scan priority, including ties. */
    private static final class ReadyQueue {
        final int[] heap;int size=0;
        ReadyQueue(int capacity){heap=new int[capacity];}
        void add(int job){int i=size++;while(i>0){int p=(i-1)/2;if(heap[p]<=job)break;heap[i]=heap[p];i=p;}heap[i]=job;}
        int peek(){return heap[0];}
        int poll(){int first=heap[0],last=heap[--size];if(size>0){int i=0;while(2*i+1<size){int c=2*i+1;if(c+1<size&&heap[c+1]<heap[c])c++;if(last<=heap[c])break;heap[i]=heap[c];i=c;}heap[i]=last;}return first;}
    }
    private static final class Schedule {
        final double[] starts,finishes,received,remaining,services,waits;
        final double total,clock;final boolean cleared;final int iterations;
        Schedule(double[] starts,double[] finishes,double[] received,double[] remaining,double[] services,
                 double[] waits,double total,double clock,boolean cleared,int iterations) {
            this.starts=starts;this.finishes=finishes;this.received=received;this.remaining=remaining;
            this.services=services;this.waits=waits;this.total=total;this.clock=clock;
            this.cleared=cleared;this.iterations=iterations;
        }
    }
    /** Complete mutable DES state. No random draws or shared mutable branch arrays. */
    private static final class EventState {
        final double tick,eta,capacity,aggregate,until;final boolean physical;
        final double[] powers,taperSoc,taperFactors,at,stop,maxKw,soc,energy,starts,finishes,received,remaining,freeAfter,rates;
        final int n,ports;final int[] owner;final boolean[] observed;final Integer[] arrivalOrder;
        final List<Integer> cancellable=new ArrayList<>();final List<?> jobs;final ReadyQueue ready;
        double clock=0;int iterations=0,nextArrival=0,unfinishedCount=0,energyCount=0;boolean terminal=false;
        EventState(double tick,double eta,double capacity,double[] powers,List<?> jobs,double aggregate,double until,
                   double[] taperSoc,double[] taperFactors,boolean physical) {
            this.tick=tick;this.eta=eta;this.capacity=capacity;this.powers=powers;this.jobs=jobs;
            this.aggregate=aggregate;this.until=until;this.taperSoc=taperSoc;this.taperFactors=taperFactors;this.physical=physical;
            n=jobs.size();ports=powers.length;
            at=new double[n];stop=new double[n];maxKw=new double[n];soc=new double[n];energy=new double[n];
            starts=new double[n];finishes=new double[n];received=new double[n];remaining=new double[n];
            Arrays.fill(starts,-1.0);Arrays.fill(finishes,-1.0);
            owner=new int[ports];Arrays.fill(owner,-1);observed=new boolean[ports];freeAfter=new double[ports];rates=new double[ports];
            arrivalOrder=new Integer[n];ready=new ReadyQueue(n);
            for(int j=0;j<n;j++) {
                Map<?,?> job=(Map<?,?>)jobs.get(j);
                at[j]=physical?Math.max(0.0,get(job,"at",0)):Math.max(0.0,tick*Math.ceil(get(job,"at",0)/tick-1e-10));
                stop[j]=get(job,"service_until",1e100);maxKw[j]=get(job,"max_kw",0);soc[j]=get(job,"soc",0);
                energy[j]=get(job,"energy",0);remaining[j]=energy[j];
                if(!(energy[j]>=0))throw new IllegalArgumentException("Negative battery energy");
                if(stop[j]<=until+1e-9)cancellable.add(j);arrivalOrder[j]=j;
            }
            Arrays.sort(arrivalOrder,Comparator.comparingDouble(j->at[j]));
            for(int j=0;j<n;j++) {
                Map<?,?> job=(Map<?,?>)jobs.get(j);
                if(job.containsKey("port")) {
                    int p=((Number)job.get("port")).intValue();
                    if(observed[p])throw new IllegalArgumentException("Duplicate observed port");
                    observed[p]=true;starts[j]=0.0;if(remaining[j]==0.0)finishes[j]=0.0;else owner[p]=j;
                }
            }
            for(int j=0;j<n;j++){if(finishes[j]<0.0)unfinishedCount++;if(remaining[j]>(physical?0.0:1e-9))energyCount++;}
            terminal=n==0;
        }
        /** Left limit: integrate to the fork, defer cancellations/arrivals there. */
        void advance(double boundary) {
            while(!terminal && clock<Math.min(until,boundary)-(physical?0.0:1e-10) && iterations<100000) {
                iterations++;
                for(int j:cancellable)if(finishes[j]<0.0 && clock>=stop[j]-1e-9) {
                    finishes[j]=clock;unfinishedCount--;
                    for(int p=0;p<ports;p++)if(owner[p]==j){owner[p]=-1;freeAfter[p]=clock;}
                }
                while(nextArrival<n) {
                    int j=arrivalOrder[nextArrival];
                    if(starts[j]>=0.0 || finishes[j]>=0.0){nextArrival++;continue;}
                    if(at[j]>clock+1e-9)break;
                    ready.add(j);nextArrival++;
                }
                while(ready.size>0) {
                    int j=ready.peek();if(finishes[j]>=0.0){ready.poll();continue;}
                    int selected=-1;
                    for(int p=0;p<ports;p++)if(owner[p]<0 && freeAfter[p]<=clock+1e-9 && powers[p]>0.0
                        && (selected<0 || powers[p]>powers[Math.max(0,selected)]))selected=p;
                    if(selected<0)break;
                    ready.poll();starts[j]=clock;
                    if(remaining[j]==0.0){finishes[j]=clock;unfinishedCount--;}else owner[selected]=j;
                }
                double demand=0;
                for(int p=0;p<ports;p++) {
                    int j=owner[p];double limit=0;
                    if(j>=0){double factor=taperFactors[0];for(int k=0;k<taperSoc.length;k++)if(soc[j]>=taperSoc[k]-1e-9)factor=taperFactors[k];limit=Math.max(0.0,maxKw[j]*factor);}
                    rates[p]=Math.max(0.0,Math.min(powers[p],limit));demand+=rates[p];
                }
                if(demand>aggregate && demand>0.0)for(int p=0;p<ports;p++)rates[p]=rates[p]*aggregate/demand;
                double interval=until-clock;boolean future=false;
                for(int j:cancellable)if(finishes[j]<0.0 && stop[j]>clock+1e-9 && stop[j]<until){interval=Math.min(interval,stop[j]-clock);future=true;}
                if(nextArrival<n){interval=Math.min(interval,at[arrivalOrder[nextArrival]]-clock);future=true;}
                for(int p=0;p<ports;p++) {
                    if(freeAfter[p]>clock+1e-9){interval=Math.min(interval,freeAfter[p]-clock);future=true;}
                    int j=owner[p];double rate=rates[p];
                    if(j>=0 && rate>0.0){future=true;interval=Math.min(interval,60.0*remaining[j]/(eta*rate));
                        for(double b:taperSoc)if(b>soc[j]+1e-7)interval=Math.min(interval,60.0*(b-soc[j])*capacity/(100.0*eta*rate));}
                }
                if(!future || interval<=0.0){terminal=true;break;}
                interval=Math.min(interval,boundary-clock);
                for(int p=0;p<ports;p++) {
                    int j=owner[p];if(j<0)continue;
                    double delivered=Math.min(remaining[j],eta*rates[p]*interval/60.0),before=remaining[j];remaining[j]-=delivered;
                    if(before>(physical?0.0:1e-9) && remaining[j]<=(physical?0.0:1e-9))energyCount--;
                    received[j]+=delivered;soc[j]+=100.0*delivered/capacity;
                    if(remaining[j]==0.0 || (!physical && energy[j]>1e-9 && remaining[j]<=1e-9)) {
                        finishes[j]=clock+interval;unfinishedCount--;owner[p]=-1;
                        freeAfter[p]=physical?clock+interval:tick*Math.ceil((clock+interval)/tick-1e-10);
                        if(!physical && freeAfter[p]<=clock)freeAfter[p]=tick*(Math.floor(clock/tick)+1.0);
                    }
                }
                clock+=interval;if(energyCount==0 && unfinishedCount==0)terminal=true;
            }
        }
        private static double[] insert(double[] old,int index,double value) {
            double[] copy=new double[old.length+1];System.arraycopy(old,0,copy,0,index);copy[index]=value;
            System.arraycopy(old,index,copy,index+1,old.length-index);return copy;
        }
        /** O(n) snapshot copy: do not parse/sort the whole scenario again. */
        EventState(EventState old,List<?> inserted,int index) {
            tick=old.tick;eta=old.eta;capacity=old.capacity;aggregate=old.aggregate;until=old.until;physical=old.physical;
            powers=old.powers;taperSoc=old.taperSoc;taperFactors=old.taperFactors;jobs=inserted;n=old.n+1;ports=old.ports;
            Map<?,?> probe=(Map<?,?>)inserted.get(index);double raw=get(probe,"at",0);
            at=insert(old.at,index,physical?Math.max(0.0,raw):Math.max(0.0,tick*Math.ceil(raw/tick-1e-10)));
            stop=insert(old.stop,index,get(probe,"service_until",1e100));maxKw=insert(old.maxKw,index,get(probe,"max_kw",0));
            soc=insert(old.soc,index,get(probe,"soc",0));energy=insert(old.energy,index,get(probe,"energy",0));
            if(!(energy[index]>=0))throw new IllegalArgumentException("Negative battery energy");
            starts=insert(old.starts,index,-1);finishes=insert(old.finishes,index,-1);
            received=insert(old.received,index,0);remaining=insert(old.remaining,index,energy[index]);
            owner=old.owner.clone();for(int p=0;p<ports;p++)if(owner[p]>=index)owner[p]++;
            observed=old.observed.clone();freeAfter=old.freeAfter.clone();rates=old.rates.clone();ready=new ReadyQueue(n);
            arrivalOrder=new Integer[n];int cursor=0;boolean added=false;
            for(int k=0;k<n;k++) {
                int next=cursor<old.n?old.arrivalOrder[cursor]:-1;int mapped=next<index?next:next+1;
                int comparison=next<0?-1:Double.compare(at[index],old.at[next]);
                if(!added && (next<0 || comparison<0 || (comparison==0 && index<mapped))){arrivalOrder[k]=index;added=true;}
                else{arrivalOrder[k]=mapped;cursor++;}
            }
            for(int j=0;j<n;j++)if(stop[j]<=until+1e-9)cancellable.add(j);
        }
        EventState fork(List<?> inserted,int index) {
            EventState copy=new EventState(this,inserted,index);
            boolean[] processed=new boolean[n+1];
            for(int k=0;k<nextArrival;k++){int j=arrivalOrder[k];processed[j<index?j:j+1]=true;}
            while(copy.nextArrival<n+1 && processed[copy.arrivalOrder[copy.nextArrival]])copy.nextArrival++;
            for(int k=copy.nextArrival;k<n+1;k++)if(processed[copy.arrivalOrder[k]])throw new IllegalArgumentException("Noncontiguous arrival cursor at fork");
            copy.ready.size=ready.size;
            for(int k=0;k<ready.size;k++){int j=ready.heap[k];copy.ready.heap[k]=j<index?j:j+1;}
            copy.clock=clock;copy.iterations=iterations;copy.unfinishedCount=unfinishedCount+1;
            copy.energyCount=energyCount+(copy.energy[index]>(physical?0.0:1e-9)?1:0);copy.terminal=false;
            return copy;
        }
        Schedule finish() {
            advance(until);double[] waits=new double[n],services=new double[n];boolean cleared=true;double total=0;
            for(int j=0;j<n;j++) {
                if(finishes[j]<0.0 || remaining[j]>(physical?0.0:1e-9) || (energy[j]<=1e-9 && remaining[j]>0.0))cleared=false;
                waits[j]=starts[j]>=0.0?Math.max(0.0,starts[j]-at[j]):Math.max(0.0,(finishes[j]>=0.0?finishes[j]:Math.min(until,clock))-at[j]);
                services[j]=finishes[j]>=0.0?Math.max(0.0,finishes[j]-starts[j]):(starts[j]>=0.0?Math.max(0.0,clock-starts[j]):0.0);total+=waits[j];
            }
            return new Schedule(starts,finishes,received,remaining,services,waits,total,clock,cleared,iterations);
        }
    }
    private static final class ForkedPair {
        final Schedule baseline,inserted;final int probeIndex,sharedIterations;final boolean fallback;
        ForkedPair(Schedule baseline,Schedule inserted,int probeIndex,int sharedIterations,boolean fallback) {
            this.baseline=baseline;this.inserted=inserted;this.probeIndex=probeIndex;this.sharedIterations=sharedIterations;this.fallback=fallback;
        }
    }
    private static ForkedPair pairedSchedule(double tick,double eta,double capacity,double[] powers,List<?> jobs,
            Map<String,Object> probe,int offset,double aggregate,double until,double[] taperSoc,double[] taperFactors,boolean physical) {
        List<Object> tail=new ArrayList<>(jobs.subList(offset,jobs.size()));tail.add(probe);
        tail.sort(Comparator.comparingDouble(j->get((Map<?,?>)j,"at",0)));
        int index=offset+tail.indexOf(probe);List<Object> inserted=new ArrayList<>(jobs.subList(0,offset));inserted.addAll(tail);
        boolean ordered=true;
        for(int j=offset+1;j<jobs.size();j++)if(get((Map<?,?>)jobs.get(j),"at",0)<get((Map<?,?>)jobs.get(j-1),"at",0))ordered=false;
        double raw=get(probe,"at",0),arrival=physical?Math.max(0.0,raw):Math.max(0.0,tick*Math.ceil(raw/tick-1e-10));
        if(ordered && arrival<until-1e-10) {
            EventState shared=new EventState(tick,eta,capacity,powers,jobs,aggregate,until,taperSoc,taperFactors,physical);
            shared.advance(arrival);int sharedIterations=shared.iterations;
            EventState with;
            try {with=shared.fork(inserted,index);} catch(IllegalArgumentException ambiguous) {
                return new ForkedPair(scheduleRaw(tick,eta,capacity,powers,jobs,aggregate,until,taperSoc,taperFactors,physical),
                    scheduleRaw(tick,eta,capacity,powers,inserted,aggregate,until,taperSoc,taperFactors,physical),index,0,true);
            }
            Schedule baseline=shared.finish(),candidate=with.finish();
            if(baseline.iterations<100000 && candidate.iterations<100000)
                return new ForkedPair(baseline,candidate,index,sharedIterations,false);
        }
        return new ForkedPair(scheduleRaw(tick,eta,capacity,powers,jobs,aggregate,until,taperSoc,taperFactors,physical),
            scheduleRaw(tick,eta,capacity,powers,inserted,aggregate,until,taperSoc,taperFactors,physical),index,0,true);
    }
    private static Shadow[] shadowPair(IScope scope,Map<?,?> snapshot,double[] releases,List<?> jobs,Map<String,Object> probe,IMap<String,Object> payload) {
        double[] powers=array(snapshot.get("powers"));List<Object> all=new ArrayList<>();
        if(snapshot.containsKey("busy"))all.addAll(values(snapshot.get("busy")));
        else for(int p=0;p<powers.length;p++)if(releases[p]>1e-9){Map<String,Object> busy=new LinkedHashMap<>();
            busy.put("port",p);busy.put("at",0.0);busy.put("energy",get(payload,"efficiency",.9)*powers[p]*releases[p]/60.0);busy.put("max_kw",powers[p]);all.add(busy);}
        int offset=all.size();all.addAll(jobs);
        ForkedPair pair=pairedSchedule(get(payload,"step",60)/60.0,get(payload,"efficiency",.9),get(payload,"capacity",60),powers,all,probe,offset,
            get(snapshot,"aggregate_kw",sum(scope,powers)),1e6,array(payload.get("taper_soc")),array(payload.get("taper_factors")),Boolean.TRUE.equals(payload.get("physical_forecast_clearance")));
        Schedule[] schedules={pair.baseline,pair.inserted};Shadow[] result=new Shadow[2];
        for(int k=0;k<2;k++){double[] waits=Arrays.copyOfRange(schedules[k].waits,offset,schedules[k].waits.length);
            result[k]=new Shadow(waits,Arrays.copyOfRange(schedules[k].services,offset,schedules[k].services.length),sum(scope,waits));}
        return result;
    }

    private static final class Shadow {
        final double[] waits,services;final double total;
        Shadow(double[] waits,double[] services,double total) {this.waits=waits;this.services=services;this.total=total;}
    }
    private static Shadow shadow(IScope scope,Map<?,?> snapshot,double[] releases,List<?> sourceJobs,IMap<String,Object> payload) {
        double[] powers=array(snapshot.get("powers"));List<Object> backlog=new ArrayList<>();
        if(snapshot.containsKey("busy"))backlog.addAll(values(snapshot.get("busy")));
        else for(int p=0;p<powers.length;p++)if(releases[p]>1e-9) {
            Map<String,Object> job=new LinkedHashMap<>();
            job.put("port",p);job.put("at",0.0);job.put("energy",get(payload,"efficiency",.9)*powers[p]*releases[p]/60.0);
            job.put("max_kw",powers[p]);backlog.add(job);
        }
        int offset=backlog.size();backlog.addAll(sourceJobs);
        boolean exact=Boolean.TRUE.equals(payload.get("exact_prediction_schedule"));
        if(exact && (!Boolean.TRUE.equals(payload.get("physical_forecast_clearance")) || Boolean.TRUE.equals(payload.get("incremental_externality"))))
            throw new IllegalArgumentException("Exact forecast candidate requires physical clock and separate paired branches");
        Schedule result=exact?exactConstantQueue(get(payload,"efficiency",.9),powers,backlog,get(snapshot,"aggregate_kw",sum(scope,powers)),1e6,array(payload.get("taper_factors"))):scheduleRaw(get(payload,"step",60)/60.0,get(payload,"efficiency",.9),get(payload,"capacity",60),
            powers,backlog,get(snapshot,"aggregate_kw",sum(scope,powers)),1e6,
            array(payload.get("taper_soc")),array(payload.get("taper_factors")),Boolean.TRUE.equals(payload.get("physical_forecast_clearance")));
        double[] waits=Arrays.copyOfRange(result.waits,offset,result.waits.length);
        double[] services=Arrays.copyOfRange(result.services,offset,result.services.length);
        return new Shadow(waits,services,sum(scope,waits));
    }

    /** Independently keyed Fisher-Yates block; each complete block visits every prior once. */
    public static int[] stratifiedPriorPermutation(double seed,int entity,int block,int size) {
        if(size<=0 || block<0)throw new IllegalArgumentException("Invalid prior sampling block");
        int[] permutation=new int[size];for(int j=0;j<size;j++)permutation[j]=j;
        for(int j=size-1;j>0;j--) {
            int chosen=Math.min(j,(int)(uniform(seed,1320,entity,block*size+j)*(j+1)));
            int previous=permutation[j];permutation[j]=permutation[chosen];permutation[chosen]=previous;
        }
        return permutation;
    }

    @operator(value={"ranr_kernel_estimate"}, can_be_const=false,
              type=IType.MAP,index_type=IType.STRING,content_type=IType.NONE)
    public static IMap<String,Object> estimate(IScope scope,IMap<String,Object> payload) {
        if(Boolean.TRUE.equals(payload.get("exact_prediction_schedule")) && (!Boolean.TRUE.equals(payload.get("physical_forecast_clearance")) || Boolean.TRUE.equals(payload.get("incremental_externality"))))
            throw new IllegalArgumentException("Exact forecast candidate requires physical clock and separate paired branches");
        Map<?,?> supplied=map(payload.get("snapshot")), observation=map(payload.get("observation"));
        IMap<String,Object> request=record(map(payload.get("request")));
        int sid=integer(supplied.get("sid")),entity=integer(request.get("key")),samples=integer(payload.get("samples"));
        double seed=get(payload,"seed",0),efficiency=get(payload,"efficiency",.9);
        String method=String.valueOf(payload.get("method"));
        if(request.containsKey("energy_by_station"))request.put("energy",values(request.get("energy_by_station")).get(sid));
        Map<?,?> priors=map(payload.get("priors"));
        IMap<Integer,Object> scenarioCache=(IMap<Integer,Object>)payload.get("scenario_cache");
        double[] releaseFractions=array(payload.get("release_fractions")),energyFractions=array(payload.get("energy_fractions"));
        double[] waits=new double[samples],externalities=new double[samples],charges=new double[samples],workloads=new double[samples];
        ContextMemo memo=new ContextMemo(map(payload.get("response_prior")),get(payload,"defer",.05),get(payload,"comply",.6));
        int generations=0,futureCalls=0,queueCalls=0,congested=0;long externalNanos=0,pairedNanos=0;
        boolean stratify=Boolean.TRUE.equals(payload.get("stratified_priors"));
        boolean reportCounts=Boolean.TRUE.equals(payload.get("report_prior_counts"));
        int[] permutation=null,priorCounts=null;int priorBlock=-1;
        for(int sample=0;sample<samples;sample++) {
            Map<?,?> snapshot=supplied;
            if("prior".equals(snapshot.get("source"))) {
                List<?> pool=priors.containsKey(sid)?values(priors.get(sid)):Collections.emptyList();
                if(!pool.isEmpty()) {
                    int selectedPrior;
                    if(stratify) {
                        int block=sample/pool.size();
                        if(block!=priorBlock){permutation=stratifiedPriorPermutation(seed,entity,block,pool.size());priorBlock=block;}
                        selectedPrior=permutation[sample%pool.size()];
                    } else selectedPrior=Math.min(pool.size()-1,(int)(uniform(seed,320,entity,sample)*pool.size()));
                    if(reportCounts){if(priorCounts==null)priorCounts=new int[pool.size()];priorCounts[selectedPrior]++;}
                    IMap<String,Object> current=record(map(pool.get(selectedPrior)));
                    current.put("issued",observation.get("at"));current.put("source","prior");snapshot=current;
                }
            }
            double[] powers=array(snapshot.get("powers")),lo=array(snapshot.get("release_lo")),hi=array(snapshot.get("release_hi"));
            double[] releases=new double[powers.length];
            for(int j=0;j<powers.length;j++) {
                int selected=Math.min(releaseFractions.length-1,(int)(uniform(seed,321,entity*4099+sample,sid*1000+j)*releaseFractions.length));
                releases[j]=lo[j]+(hi[j]-lo[j])*releaseFractions[selected];
            }
            IList<IMap<String,Object>> jobs=GamaListFactory.create(Types.MAP);
            for(Object item:values(snapshot.get("queue"))) {
                Map<?,?> job=map(item);
                int selected=Math.min(energyFractions.length-1,(int)(uniform(seed,322,entity*4099+sample,sid*1000+jobs.size())*energyFractions.length));
                double energy=get(job,"low",0)+(get(job,"high",0)-get(job,"low",0))*energyFractions[selected];
                double until=get(job,"service_until",1e100);
                if(job.containsKey("token") && observation.containsKey("resolutions"))for(Object res:values(observation.get("resolutions"))) {
                    Map<?,?> resolution=map(res);
                    if(Objects.equals(resolution.get("token"),job.get("token")) && "cancelled".equals(resolution.get("status")))
                        until=Math.min(until,Math.max(0.0,get(resolution,"at",0)-get(snapshot,"issued",0)));
                }
                IMap<String,Object> entry=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);
                entry.put("at",0.0);entry.put("energy",energy);entry.put("max_kw",job.get("max_kw"));
                entry.put("soc",get(job,"soc",0));entry.put("service_until",until);entry.put("probe",false);jobs.add(entry);
            }
            double arrival=0;
            if(!method.equals("No-Prediction")) {
                double age="prior".equals(supplied.get("source"))?0.0:Math.max(0.0,get(observation,"at",0)-get(snapshot,"issued",0));
                arrival=age+array(request.get("travel"))[sid]*eta(seed,entity,sample,array(payload.get("etas")));
                futureCalls++;
                List<?> absolute;
                if(Boolean.TRUE.equals(payload.get("reuse")) && scenarioCache.containsKey(sample))absolute=values(scenarioCache.get(sample));
                else {
                    IMap<String,Object> futureInput=record(payload);futureInput.put("request",request);futureInput.put("sample",sample);
                    absolute=futureRaw(scope,futureInput,memo);generations++;
                    if(Boolean.TRUE.equals(payload.get("reuse")))scenarioCache.put(sample,absolute);
                }
                double origin=get(snapshot,"issued",0);
                for(Object item:absolute) {
                    Map<?,?> job=map(item);if(integer(job.get("sid"))!=sid || get(job,"at",0)<=origin)continue;
                    jobs.add(arrival(job.get("sid"),get(job,"at",0)-origin,job.get("energy"),job.get("max_kw"),get(job,"service_until",1e100)-origin));
                }
            }
            IMap<String,Object> probe=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);
            probe.put("at",arrival);probe.put("energy",request.get("energy"));probe.put("max_kw",request.get("max_kw"));
            probe.put("service_until",1e100);probe.put("probe",true);
            IList<IMap<String,Object>> withProbe=GamaListFactory.create(Types.MAP);withProbe.addAll(jobs);withProbe.add(probe);
            withProbe.sort(Comparator.comparingDouble(row->get(row,"at",0)));int probeIndex=withProbe.indexOf(probe);
            long insertedStart=System.nanoTime();
            Shadow inserted,baseline=null;
            if(Boolean.TRUE.equals(payload.get("incremental_externality")) && !method.equals("No-Prediction")) {
                long pairedStart=System.nanoTime();
                Shadow[] pair=shadowPair(scope,snapshot,releases,jobs,probe,payload);baseline=pair[0];inserted=pair[1];
                externalNanos+=System.nanoTime()-pairedStart;
            } else inserted=shadow(scope,snapshot,releases,withProbe,payload);
            pairedNanos+=System.nanoTime()-insertedStart;
            queueCalls++;
            double waiting=inserted.waits[probeIndex];waits[sample]=waiting;
            if(waiting>5.0)congested++;
            double nominal=inserted.services[probeIndex];double maxPower=powers[0];
            for(double v:powers)maxPower=Math.max(maxPower,v);
            charges[sample]=nominal>0.0?nominal:60.0*get(request,"energy",0)/(efficiency*Math.max(1e-9,Math.min(maxPower,get(request,"max_kw",0))));
            double[] energies=new double[jobs.size()];for(int j=0;j<jobs.size();j++)energies[j]=get(jobs.get(j),"energy",0);
            workloads[sample]=sum(scope,energies);
            if(method.equals("No-Prediction"))externalities[sample]=0.0;
            else {
                boolean separateBaseline=baseline==null;long start=System.nanoTime();if(separateBaseline)baseline=shadow(scope,snapshot,releases,jobs,payload);queueCalls++;
                externalities[sample]=inserted.total-waiting-baseline.total;long elapsed=System.nanoTime()-start;externalNanos+=elapsed;if(separateBaseline)pairedNanos+=elapsed;
            }
        }
        double meanWait=mean(scope,waits);double[] squared=new double[samples];
        for(int i=0;i<samples;i++)squared[i]=Math.pow(waits[i]-meanWait,2.0);
        double spread=Math.sqrt(mean(scope,squared));
        double age="prior".equals(supplied.get("source"))?get(payload,"ttl",180):Math.max(0.0,get(observation,"at",0)-get(supplied,"issued",0));
        IMap<String,Object> result=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);
        result.put("mean",meanWait);result.put("raw_mean",meanWait);result.put("charge",mean(scope,charges));
        result.put("workload_kwh",mean(scope,workloads));result.put("congestion_probability",(double)congested/samples);
        result.put("p95",quantile(waits,.95));result.put("externality",mean(scope,externalities));result.put("raw_externality",mean(scope,externalities));
        result.put("uncertainty",spread+Math.min(age,get(payload,"ttl",180)));
        result.put("source",method.equals("No-Prediction")?"snapshot_fifo_zero":supplied.get("source"));
        IMap<String,Object> output=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);
        output.put("result",result);output.put("queue_calls",queueCalls);output.put("future_calls",futureCalls);
        output.put("generations",generations);output.put("paired_schedule_ms",pairedNanos/1e6);output.put("externality_ms",externalNanos/1e6);
        if(reportCounts){IList<Integer> counts=GamaListFactory.create(Types.INT);if(priorCounts!=null)for(int value:priorCounts)counts.add(value);output.put("prior_counts",counts);}
        return output;
    }

    private static double uniform(double master,int domain,int entity,int draw) {
        // For integral registered seeds, every operation in the original double
        // construction is an exact integer below2^53. The split-square is x*x
        // modulo2^31-1; x*x fits signed long. Floor modulus preserves negative
        // keyed integers. Nonintegral/large seeds retain the original path.
        double absolute=Math.abs(master);
        if(absolute<=2147483647.0 && absolute==Math.floor(absolute)) {
            final long modulus=2147483647L;
            long value=1L+(long)absolute%(modulus-1L);
            for(int part:new int[]{domain,entity,draw}) {
                value=Math.floorMod(value*48271L+(long)part+1L,modulus);
                value=(value*16807L+1L)%modulus;
            }
            for(int mixing=0;mixing<3;mixing++) {
                value=(value*value)%modulus;
                value=(value*16807L+1L)%modulus;
            }
            return Math.max(1e-12,Math.min(1.0-1e-12,(double)value/(double)modulus));
        }
        return uniformReference(master,domain,entity,draw);
    }
    private static double uniformReference(double master,int domain,int entity,int draw) {
        double modulus=2147483647.0;
        double value=1.0+Math.abs(master)-Math.floor(Math.abs(master)/(modulus-1.0))*(modulus-1.0);
        for(int part:new int[]{domain,entity,draw}) {
            value=value*48271.0+(double)part+1.0;value=value-Math.floor(value/modulus)*modulus;
            value=value*16807.0+1.0;value=value-Math.floor(value/modulus)*modulus;
        }
        for(int mixing=1;mixing<=3;mixing++) {
            double high=Math.floor(value/32768.0),low=value-high*32768.0;
            double square=high*high*32768.0;square=square-Math.floor(square/modulus)*modulus;
            square=square*32768.0+2.0*high*low*32768.0+low*low;
            value=square-Math.floor(square/modulus)*modulus;
            value=value*16807.0+1.0;value=value-Math.floor(value/modulus)*modulus;
        }
        return Math.max(1e-12,Math.min(1.0-1e-12,value/modulus));
    }
    private static int categorical(double[] probabilities,double uniform) {
        double cumulative=0;
        for(int k=0;k<probabilities.length;k++) {cumulative+=probabilities[k];if(uniform<cumulative)return k;}
        return probabilities.length-1;
    }
    private static double[] base(double[] travel) {
        double[] result=new double[travel.length];double total=0;
        for(int i=0;i<result.length;i++) {result[i]=travel[i]<0?0:Math.exp(-travel[i]/15.0);total+=result[i];}
        if(total>0) for(int i=0;i<result.length;i++)result[i]=result[i]/total;
        return result;
    }
    private static double[] mass(double[] travel,int recommended,String context,Map<?,?> prior,double defer,double comply) {
        double[] b=base(travel),result=new double[b.length+1];
        for(int i=0;i<b.length;i++)result[i]=(1.0-defer)*(1.0-comply)*b[i];
        if(recommended>=0 && recommended<b.length)result[recommended]+=(1.0-defer)*comply;
        result[b.length]=defer;
        if(!prior.containsKey(context) && prior.containsKey("default"))context="default";
        if(prior.containsKey(context)) {
            Map<?,?> row=map(prior.get(context));
            double other=get(row,"other",0),follow=get(row,"match",0),outside=get(row,"outside",0);
            double[] alternative=b.clone();if(recommended>=0)alternative[recommended]=0.0;
            double available=0;for(double v:alternative)available+=v;
            for(int i=0;i<b.length;i++)result[i]=available>0.0?other*alternative[i]/available:0.0;
            if(recommended>=0)result[recommended]+=follow+(available<=0.0?other:0.0);
            result[b.length]=outside;
        }
        double total=0;for(double v:result)total+=v;
        if(total>0)for(int i=0;i<result.length;i++)result[i]=result[i]/total;
        return result;
    }
    private static double eta(double seed,int entity,int draw,double[] etas) {
        return etas[Math.min(etas.length-1,(int)(uniform(seed,324,entity,draw)*etas.length))];
    }
    private static IMap<String,Object> arrival(Object sid,double at,Object energy,Object maxKw,double until) {
        return GamaMapFactory.wrap(Types.STRING,Types.NO_TYPE,true,new ArrivalMap(sid,at,energy,maxKw,until));
    }

    @operator(value={"ranr_kernel_future"}, can_be_const=false,
              type=IType.LIST, content_type=IType.MAP)
    public static IList<IMap<String,Object>> future(IScope scope,IMap<String,Object> input) {
        return futureRaw(scope,input,new ContextMemo(map(input.get("response_prior")),get(input,"defer",.05),get(input,"comply",.6)));
    }
    private static IList<IMap<String,Object>> futureRaw(IScope scope,IMap<String,Object> input,ContextMemo memo) {
        Map<?,?> observation=map(input.get("observation")), request=map(input.get("request"));
        double seed=get(input,"seed",0), horizon=get(input,"horizon",120),probability=get(input,"probability",1);
        double defer=get(input,"defer",.05),comply=get(input,"comply",.6),priorRate=get(input,"prior_rate",.06);
        double[] etas=array(input.get("etas")),requestTravel=array(request.get("travel"));
        Map<?,?> priors=map(input.get("response_prior")), contextsByIssuer=map(input.get("contexts"));
        double now=get(observation,"at",0),origin=get(observation,"origin",now),maxTravel=requestTravel[0];
        for(double v:requestTravel)maxTravel=Math.max(maxTravel,v);
        double end=now+maxTravel+horizon;
        if(observation.containsKey("snapshots"))for(Object item:values(observation.get("snapshots"))) {
            Map<?,?> snapshot=map(item);
            if(!"prior".equals(snapshot.get("source")))origin=Math.min(origin,get(snapshot,"issued",0));
        }
        int entity=integer(request.get("key"))*4099+integer(input.get("sample"));
        IList<IMap<String,Object>> arrivals=GamaListFactory.create(Types.MAP);
        for(Object item:values(observation.get("exposure"))) {
            Map<?,?> cohort=map(item);ContextMemo.PreparedContext prepared=memo.get(cohort);double[] travel=prepared.travel;
            double[] mass=prepared.mass(integer(cohort.get("recommended")));
            int count=integer(cohort.get("count"));
            for(int k=0;k<count;k++) {
                int draw=integer(cohort.get("key"))*131+k;
                if(uniform(seed,327,entity,draw)>probability)continue;
                int chosen=categorical(mass,uniform(seed,301,entity,draw));if(chosen>=travel.length)continue;
                double factor=eta(seed,entity,draw,etas);
                if(observation.containsKey("snapshots")) {
                    Map<?,?> candidate=map(values(observation.get("snapshots")).get(chosen));
                    if(candidate.containsKey("anonymous_count") && (!cohort.containsKey("token") || Boolean.TRUE.equals(cohort.get("anonymous")))) {
                        double since=get(candidate,"anonymous_window",0),until=get(candidate,"issued",0);
                        List<Double> inside=new ArrayList<>(),outside=new ArrayList<>();
                        for(double v:etas) {
                            double at=get(cohort,"issued",0)+v*travel[chosen];
                            if(at>since && at<=until)inside.add(v);else outside.add(v);
                        }
                        double p=(double)inside.size()/etas.length,other=Math.max(0.0,priorRate*(until-since));
                        int observed=integer(candidate.get("anonymous_count"));double posterior;
                        if(observed<=0 || p<=0.0)posterior=0.0;
                        else if(p>=1.0)posterior=1.0;
                        else {double a=p*observed,b=(1.0-p)*Math.max(0.0,other);posterior=a/Math.max(1e-12,a+b);}
                        List<Double> conditioned=uniform(seed,325,entity,draw)<posterior?inside:outside;
                        if(!conditioned.isEmpty())factor=conditioned.get(Math.min(conditioned.size()-1,(int)(uniform(seed,326,entity,draw)*conditioned.size())));
                    }
                }
                double absolute=get(cohort,"issued",0)+factor*travel[chosen];
                if(absolute>origin+1e-10 && absolute<=end)
                    arrivals.add(arrival(chosen,absolute,cohort.containsKey("energy_by_station")?values(cohort.get("energy_by_station")).get(chosen):cohort.get("energy"),cohort.get("max_kw"),1e100));
            }
        }
        double[] marks=array(observation.get("watermarks")),rates=array(observation.get("rates"));
        for(String stream:new String[]{"unseen_foreground","background"})for(int issuer=0;issuer<rates.length;issuer++) {
            double begin=stream.equals("background")?now:Math.max(0.0,Math.max(now-get(input,"lookback",0),marks[issuer]));
            double rate=rates[issuer],stop=stream.equals("background")?Math.min(end,get(input,"warmup",0)+get(input,"measure",0)):now;
            double issuance=begin;int index=0;
            if(rate<=0.0 || !Boolean.TRUE.equals(input.get("has_arrival_prior")))continue;
            while(issuance<stop) {
                int draw=issuer*100000+index+(stream.equals("background")?10000000:0);index++;
                issuance=issuance-Math.log(uniform(seed,311,entity,draw))/rate;
                if(issuance>=stop)break;
                List<?> contexts=contextsByIssuer.containsKey(issuer)?values(contextsByIssuer.get(issuer)):Collections.emptyList();
                if(contexts.isEmpty())continue;
                Map<?,?> context=map(contexts.get(Math.min(contexts.size()-1,(int)(uniform(seed,312,entity,draw)*contexts.size()))));
                ContextMemo.PreparedContext prepared=memo.get(context);double[] travel=prepared.travel;
                int offer=categorical(prepared.base,uniform(seed,314,entity,draw));
                double[] mass=prepared.mass(offer);
                if(uniform(seed,328,entity,draw)>probability)continue;
                int chosen=categorical(mass,uniform(seed,313,entity,draw));if(chosen>=travel.length)continue;
                double absolute=issuance+travel[chosen]*eta(seed,entity,draw+1000000,etas);
                if(absolute>origin && absolute<=end)
                    arrivals.add(arrival(chosen,absolute,context.containsKey("energy_by_station")?values(context.get("energy_by_station")).get(chosen):context.get("energy"),context.get("max_kw"),1e100));
            }
        }
        if(observation.containsKey("resolutions"))for(Object item:values(observation.get("resolutions"))) {
            Map<?,?> resolution=map(item);
            double at=get(resolution,"arrival_at",get(resolution,"at",0));
            if(("arrived".equals(resolution.get("status")) || resolution.containsKey("arrival_at")) && resolution.containsKey("energy") && at>origin && at<=now) {
                double until=get(resolution,"service_until",1e100);
                if("cancelled".equals(resolution.get("status")))until=Math.min(until,get(resolution,"at",0));
                arrivals.add(arrival(resolution.get("source"),at,resolution.get("energy"),resolution.get("max_kw"),until));
            }
        }
        arrivals.sort(Comparator.comparingDouble(row->get(row,"at",0)));
        return arrivals;
    }

    // Earliest representable boundary whose elapsed interval covers a positive
    // local completion. Preserve exact local finish and all external timestamps.
    static double completionBoundary(double origin, double finish) {
        if (!(finish>0.0) || !Double.isFinite(finish)) return -1.0;
        double boundary=origin+finish;
        if (boundary<=origin || boundary-origin<finish) boundary=Math.nextUp(boundary);
        if (!Double.isFinite(boundary) || !(boundary>origin) || boundary-origin<finish)
            throw new IllegalArgumentException("Unrepresentable completion boundary");
        return boundary;
    }

    @operator(value={"ranr_kernel_schedule"}, can_be_const=false,
              type=IType.MAP, index_type=IType.STRING, content_type=IType.NONE)
    public static IMap<String,Object> schedule(IScope scope, IMap<String,Object> input) {
        if(Boolean.TRUE.equals(input.get("exact_owned_physics")))return exactOwned(input);
        Schedule value=scheduleRaw(get(input,"step",60)/60.0,get(input,"efficiency",.9),get(input,"capacity",60),
            array(input.get("powers")),values(input.get("jobs")),get(input,"aggregate",0),get(input,"until",0),
            array(input.get("taper_soc")),array(input.get("taper_factors")),Boolean.TRUE.equals(input.get("physical_clearance")));
        IMap<String,Object> result=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);
        result.put("starts",list(value.starts));result.put("finishes",list(value.finishes));result.put("delivered",list(value.received));
        double[] dispatchAt=new double[value.finishes.length];
        List<?> dispatchJobs=values(input.get("jobs"));
        for(int j=0;j<dispatchAt.length;j++)
            dispatchAt[j]=completionBoundary(get((Map<?,?>)dispatchJobs.get(j),"absolute_from",0),value.finishes[j]);
        result.put("dispatch_at",list(dispatchAt));
        result.put("remaining",list(value.remaining));result.put("services",list(value.services));result.put("nominal_services",list(value.services));
        result.put("waits",list(value.waits));result.put("total",value.total);result.put("cleared",value.cleared);
        if(Boolean.TRUE.equals(input.get("audit_state"))) {
            IList<Object> audit=GamaListFactory.create(Types.NO_TYPE);
            List<?> auditJobs=values(input.get("jobs"));
            for(int j=0;j<auditJobs.size();j++) {
                Map<?,?> job=(Map<?,?>)auditJobs.get(j);
                IMap<String,Object> row=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);
                double requested=get(job,"requested_total",0), before=get(job,"delivered_total",0);
                row.put("identity",job.get("identity"));
                row.put("requested_hex",Double.toHexString(requested));
                row.put("before_delivered_hex",Double.toHexString(before));
                row.put("input_energy_hex",Double.toHexString(get(job,"energy",0)));
                row.put("received_hex",Double.toHexString(value.received[j]));
                row.put("remaining_hex",Double.toHexString(value.remaining[j]));
                row.put("post_delivered_hex",Double.toHexString(before+value.received[j]));
                row.put("post_subtracted_remaining_hex",Double.toHexString(requested-(before+value.received[j])));
                row.put("finish_hex",Double.toHexString(value.finishes[j]));
                // Diagnostic only: retain exact clock arithmetic across the GAML/JSON boundary.
                double localFinish=value.finishes[j], absoluteFrom=get(job,"absolute_from",0);
                double absoluteFinish=absoluteFrom+localFinish;
                row.put("horizon_hex",Double.toHexString(get(input,"until",0)));
                row.put("absolute_finish_hex",Double.toHexString(absoluteFinish));
                row.put("roundtrip_elapsed_hex",Double.toHexString(absoluteFinish-absoluteFrom));
                row.put("finish_excluded_by_cutoff",localFinish>0.0 && localFinish<=1e-10);
                row.put("positive_finish_nonadvancing",localFinish>0.0 && absoluteFinish==absoluteFrom);
                row.put("scheduler_iterations",value.iterations);
                row.put("scheduler_clock_hex",Double.toHexString(value.clock));
                row.put("from_hex",Double.toHexString(get(job,"absolute_from",0)));
                row.put("to_hex",Double.toHexString(get(job,"absolute_until",0)));
                audit.add(row);
            }
            result.put("state_audit",audit);
        }
        result.put("duration",value.clock);result.put("iterations",value.iterations);return result;
    }
    private static Schedule scheduleRaw(double tick,double eta,double capacity,double[] powers,List<?> jobs,
                                        double aggregate,double until,double[] taperSoc,double[] taperFactors) {
        return scheduleRaw(tick,eta,capacity,powers,jobs,aggregate,until,taperSoc,taperFactors,false);
    }
    private static Schedule scheduleRaw(double tick,double eta,double capacity,double[] powers,List<?> jobs,
                                        double aggregate,double until,double[] taperSoc,double[] taperFactors,
                                        boolean physicalClearance) {
        int n=jobs.size(), ports=powers.length;
        double[] at=new double[n], stop=new double[n], maxKw=new double[n], soc=new double[n], energy=new double[n];
        double[] starts=new double[n], finishes=new double[n], received=new double[n], remaining=new double[n];
        Arrays.fill(starts,-1.0); Arrays.fill(finishes,-1.0);
        int[] owner=new int[ports]; Arrays.fill(owner,-1);
        boolean[] observed=new boolean[ports];
        double[] freeAfter=new double[ports];
        List<Integer> cancellable=new ArrayList<>(); Integer[] arrivalOrder=new Integer[n];
        for(int j=0;j<n;j++) {
            Map<?,?> job=(Map<?,?>)jobs.get(j);
            at[j]=physicalClearance?Math.max(0.0,get(job,"at",0)):Math.max(0.0,tick*Math.ceil(get(job,"at",0)/tick-1e-10));
            stop[j]=get(job,"service_until",1e100); maxKw[j]=get(job,"max_kw",0);
            soc[j]=get(job,"soc",0); energy[j]=get(job,"energy",0); remaining[j]=energy[j];
            if(!(energy[j]>=0)) throw new IllegalArgumentException("Negative battery energy");
            if(stop[j]<=until+1e-9) cancellable.add(j);
            arrivalOrder[j]=j;
        }
        Arrays.sort(arrivalOrder,Comparator.comparingDouble(j->at[j]));
        for(int j=0;j<n;j++) {
            Map<?,?> job=(Map<?,?>)jobs.get(j);
            if(job.containsKey("port")) {
                int p=((Number)job.get("port")).intValue();
                if(observed[p]) throw new IllegalArgumentException("Duplicate observed port");
                observed[p]=true; starts[j]=0.0;
                if(remaining[j]==0.0) finishes[j]=0.0; else owner[p]=j;
            }
        }
        double clock=0; int iterations=0, nextArrival=0, unfinishedCount=0, energyCount=0;
        for(int j=0;j<n;j++){if(finishes[j]<0.0)unfinishedCount++;if(remaining[j]>(physicalClearance?0.0:1e-9))energyCount++;}
        ReadyQueue ready=new ReadyQueue(n);double[] rates=new double[ports];
        while(n>0 && clock<until-(physicalClearance?0.0:1e-10) && iterations<100000) {
            iterations++;
            for(int j:cancellable) if(finishes[j]<0.0 && clock>=stop[j]-1e-9) {
                finishes[j]=clock;unfinishedCount--;
                for(int p=0;p<ports;p++) if(owner[p]==j) {owner[p]=-1;freeAfter[p]=clock;}
            }
            while(nextArrival<n) {
                int j=arrivalOrder[nextArrival];
                if(starts[j]>=0.0 || finishes[j]>=0.0) {nextArrival++;continue;}
                if(at[j]>clock+1e-9)break;
                ready.add(j);nextArrival++;
            }
            while(ready.size>0) {
                int j=ready.peek();
                if(finishes[j]>=0.0) {ready.poll();continue;}
                int selected=-1;
                for(int p=0;p<ports;p++) if(owner[p]<0 && freeAfter[p]<=clock+1e-9 && powers[p]>0.0
                        && (selected<0 || powers[p]>powers[Math.max(0,selected)])) selected=p;
                if(selected<0) break;
                ready.poll();starts[j]=clock;
                if(remaining[j]==0.0) {finishes[j]=clock;unfinishedCount--;} else owner[selected]=j;
            }
            double demand=0;
            for(int p=0;p<ports;p++) {
                int j=owner[p]; double limit=0;
                if(j>=0) {
                    double factor=taperFactors[0];
                    for(int k=0;k<taperSoc.length;k++) if(soc[j]>=taperSoc[k]-1e-9) factor=taperFactors[k];
                    limit=Math.max(0.0,maxKw[j]*factor);
                }
                rates[p]=Math.max(0.0,Math.min(powers[p],limit)); demand+=rates[p];
            }
            if(demand>aggregate && demand>0.0) for(int p=0;p<ports;p++) rates[p]=rates[p]*aggregate/demand;
            double interval=until-clock; boolean future=false;
            for(int j:cancellable) if(finishes[j]<0.0 && stop[j]>clock+1e-9 && stop[j]<until) {
                interval=Math.min(interval,stop[j]-clock);future=true;
            }
            if(nextArrival<n) {interval=Math.min(interval,at[arrivalOrder[nextArrival]]-clock);future=true;}
            for(int p=0;p<ports;p++) {
                if(freeAfter[p]>clock+1e-9) {interval=Math.min(interval,freeAfter[p]-clock);future=true;}
                int j=owner[p];double rate=rates[p];
                if(j>=0 && rate>0.0) {
                    future=true;interval=Math.min(interval,60.0*remaining[j]/(eta*rate));
                    for(double boundary:taperSoc) if(boundary>soc[j]+1e-7)
                        interval=Math.min(interval,60.0*(boundary-soc[j])*capacity/(100.0*eta*rate));
                }
            }
            if(!future || interval<=0.0) break;
            for(int p=0;p<ports;p++) {
                int j=owner[p]; if(j<0) continue;
                double delivered=Math.min(remaining[j],eta*rates[p]*interval/60.0);
                double before=remaining[j];remaining[j]-=delivered;
                if(before>(physicalClearance?0.0:1e-9) && remaining[j]<=(physicalClearance?0.0:1e-9))energyCount--;
                received[j]+=delivered;soc[j]+=100.0*delivered/capacity;
                if(remaining[j]==0.0 || (!physicalClearance && energy[j]>1e-9 && remaining[j]<=1e-9)) {
                    finishes[j]=clock+interval;unfinishedCount--;owner[p]=-1;
                    freeAfter[p]=physicalClearance?clock+interval:tick*Math.ceil((clock+interval)/tick-1e-10);
                    if(!physicalClearance && freeAfter[p]<=clock) freeAfter[p]=tick*(Math.floor(clock/tick)+1.0);
                }
            }
            clock+=interval;
            if(energyCount==0 && unfinishedCount==0) break;
        }
        double[] waits=new double[n], services=new double[n]; boolean cleared=true;double total=0;
        for(int j=0;j<n;j++) {
            if(finishes[j]<0.0 || remaining[j]>(physicalClearance?0.0:1e-9) || (energy[j]<=1e-9 && remaining[j]>0.0)) cleared=false;
            waits[j]=starts[j]>=0.0?Math.max(0.0,starts[j]-at[j]):Math.max(0.0,(finishes[j]>=0.0?finishes[j]:Math.min(until,clock))-at[j]);
            services[j]=finishes[j]>=0.0?Math.max(0.0,finishes[j]-starts[j]):(starts[j]>=0.0?Math.max(0.0,clock-starts[j]):0.0);
            total+=waits[j];
        }
        return new Schedule(starts,finishes,received,remaining,services,waits,total,clock,cleared,iterations);
    }
    /** Experimental exact FIFO for constant per-port rates and unconstrained grid.
     * No timestamp epsilon; all exact simultaneous releases precede dispatch.
     * Unsupported physical regimes are rejected, never silently approximated.
     */
    static Schedule exactConstantQueue(double eta,double[] powers,List<?> jobs,double aggregate,double until,double[] factors) {
        if(!(eta>0.0) || !Double.isFinite(until) || until<0.0 || factors.length==0)
            throw new IllegalArgumentException("Exact FIFO input outside candidate scope");
        double sumPower=0.0;for(double power:powers){if(!Double.isFinite(power)||power<0)throw new IllegalArgumentException("Invalid port power");sumPower+=power;}
        for(double factor:factors)if(factor!=factors[0] || !(factor>0))throw new IllegalArgumentException("Exact FIFO requires constant positive taper");
        if(aggregate<sumPower)throw new IllegalArgumentException("Exact FIFO does not support grid sharing");
        int n=jobs.size(),ports=powers.length;
        ExactQ zero=ExactQ.of(0),horizon=ExactQ.of(until),clock=zero;
        ExactQ[] at=new ExactQ[n],energy=new ExactQ[n],start=new ExactQ[n],finish=new ExactQ[n],rate=new ExactQ[n];
        int[] owner=new int[ports];Arrays.fill(owner,-1);
        Integer[] arrivals=new Integer[n];int arrivalsCount=0;
        record Release(ExactQ at,int port,int job) {}
        PriorityQueue<Release> releases=new PriorityQueue<>(Comparator.comparing(Release::at).thenComparingInt(Release::port));
        for(int j=0;j<n;j++) {
            Map<?,?> job=map(jobs.get(j));at[j]=ExactQ.of(Math.max(0.0,get(job,"at",0)));energy[j]=ExactQ.of(get(job,"energy",0));
            if(energy[j].compareTo(zero)<0 || !(get(job,"max_kw",0)>0) || get(job,"service_until",1e100)<=until)
                throw new IllegalArgumentException("Exact FIFO requires nonnegative demand, positive EV power and no cancellation");
            if(job.containsKey("port")) {
                int p=integer(job.get("port"));
                if(p<0||p>=ports||owner[p]>=0||!(powers[p]>0))throw new IllegalArgumentException("Invalid observed port ownership");
                start[j]=zero;
                if(energy[j].positive())owner[p]=j;
                rate[j]=ExactQ.of(eta).mul(qmin(ExactQ.of(powers[p]),ExactQ.of(get(job,"max_kw",0)).mul(ExactQ.of(factors[0])))).div(ExactQ.of(60));
                finish[j]=energy[j].div(rate[j]);if(energy[j].positive())releases.add(new Release(finish[j],p,j));
            } else arrivals[arrivalsCount++]=j;
        }
        arrivals=Arrays.copyOf(arrivals,arrivalsCount);
        Arrays.sort(arrivals,Comparator.<Integer,ExactQ>comparing(j->at[j]).thenComparingInt(j->j));
        ArrayDeque<Integer> ready=new ArrayDeque<>();int next=0,iterations=0;
        while(next<arrivalsCount || !releases.isEmpty()) {
            ExactQ boundary=next<arrivalsCount?at[arrivals[next]]:horizon;
            if(!releases.isEmpty())boundary=qmin(boundary,releases.peek().at());
            if(boundary.compareTo(horizon)>0)break;
            clock=boundary;iterations++;
            while(!releases.isEmpty() && releases.peek().at().compareTo(clock)<=0) {
                Release r=releases.remove();if(owner[r.port()]!=r.job())throw new IllegalStateException("Exact FIFO owner changed");owner[r.port()]=-1;
            }
            while(next<arrivalsCount && at[arrivals[next]].compareTo(clock)<=0)ready.addLast(arrivals[next++]);
            while(!ready.isEmpty()) {
                int p=-1;
                for(int k=0;k<ports;k++)if(owner[k]<0&&powers[k]>0&&(p<0||powers[k]>powers[p]))p=k;
                if(p<0)break;
                int j=ready.removeFirst();start[j]=clock;if(energy[j].positive())owner[p]=j;
                rate[j]=ExactQ.of(eta).mul(qmin(ExactQ.of(powers[p]),ExactQ.of(get(map(jobs.get(j)),"max_kw",0)).mul(ExactQ.of(factors[0])))).div(ExactQ.of(60));
                finish[j]=clock.add(energy[j].div(rate[j]));if(energy[j].positive())releases.add(new Release(finish[j],p,j));
            }
            if(clock.compareTo(horizon)==0)break;
        }
        double[] starts=new double[n],finishes=new double[n],received=new double[n],remaining=new double[n],services=new double[n],waits=new double[n];
        Arrays.fill(starts,-1);Arrays.fill(finishes,-1);boolean cleared=true;double total=0;
        for(int j=0;j<n;j++) {
            if(start[j]!=null) {
                starts[j]=start[j].value();ExactQ end=qmin(finish[j],horizon);
                ExactQ duration=end.sub(start[j]);services[j]=duration.value();received[j]=qmin(energy[j],duration.mul(rate[j])).value();
                remaining[j]=energy[j].sub(qmin(energy[j],duration.mul(rate[j]))).value();
                if(finish[j].compareTo(horizon)<=0)finishes[j]=finish[j].value();else cleared=false;
                waits[j]=start[j].sub(at[j]).value();
            } else {remaining[j]=energy[j].value();waits[j]=Math.max(0.0,horizon.sub(at[j]).value());cleared=false;}
            total+=waits[j];
        }
        return new Schedule(starts,finishes,received,remaining,services,waits,total,clock.value(),cleared,iterations);
    }

    /** Experimental exact-binary arithmetic for owned ports and constant taper. */
    static final class ExactQ implements Comparable<ExactQ> {
        final java.math.BigInteger n,d;
        ExactQ(java.math.BigInteger a,java.math.BigInteger b) {
            if(b.signum()==0)throw new IllegalArgumentException("zero divisor");
            if(b.signum()<0){a=a.negate();b=b.negate();}
            java.math.BigInteger g=a.gcd(b);n=a.divide(g);d=b.divide(g);
        }
        static ExactQ of(double value) {
            if(!Double.isFinite(value))throw new IllegalArgumentException("nonfinite exact input");
            java.math.BigDecimal b=new java.math.BigDecimal(value);int s=b.scale();
            return s>=0?new ExactQ(b.unscaledValue(),java.math.BigInteger.TEN.pow(s)):
                new ExactQ(b.unscaledValue().multiply(java.math.BigInteger.TEN.pow(-s)),java.math.BigInteger.ONE);
        }
        static ExactQ parse(String value){String[] a=value.split("/");return new ExactQ(new java.math.BigInteger(a[0]),new java.math.BigInteger(a[1]));}
        ExactQ add(ExactQ b){return new ExactQ(n.multiply(b.d).add(b.n.multiply(d)),d.multiply(b.d));}
        ExactQ sub(ExactQ b){return new ExactQ(n.multiply(b.d).subtract(b.n.multiply(d)),d.multiply(b.d));}
        ExactQ mul(ExactQ b){return new ExactQ(n.multiply(b.n),d.multiply(b.d));}
        ExactQ div(ExactQ b){return new ExactQ(n.multiply(b.d),d.multiply(b.n));}
        public int compareTo(ExactQ b){return n.multiply(b.d).compareTo(b.n.multiply(d));}
        boolean positive(){return n.signum()>0;}
        double value(){return new java.math.BigDecimal(n).divide(new java.math.BigDecimal(d),java.math.MathContext.DECIMAL128).doubleValue();}
        double ceiling(){double v=value();if(of(v).compareTo(this)<0)v=Math.nextUp(v);double below=Math.nextDown(v);if(Double.isFinite(below)&&of(below).compareTo(this)>=0)v=below;return v;}
        public String toString(){return n+"/"+d;}
    }
    static ExactQ qmin(ExactQ a,ExactQ b){return a.compareTo(b)<=0?a:b;}
    static record ExactOwnedResult(double[] remaining,double[] delivered,double[] finishes,double[] absolute,double[] dispatch,String[] states,double[] services,List<Map<String,Object>> events,String[] socStates,double[] socValues) {}
    static ExactOwnedResult exactOwnedData(Map<?,?> input) {
        double[] marks=array(input.get("taper_soc")),factors=array(input.get("taper_factors"));
        if(factors.length==0 || (marks.length!=0 && marks.length!=factors.length))throw new IllegalArgumentException("Invalid taper profile");
        for(double factor:factors)if(!Double.isFinite(factor)||factor<0)throw new IllegalArgumentException("Invalid taper factor");
        for(int k=0;k<marks.length;k++)if(!Double.isFinite(marks[k])||marks[k]<0||marks[k]>100||(k>0&&marks[k]<=marks[k-1]))throw new IllegalArgumentException("Invalid taper boundary");
        ExactQ capacity=ExactQ.of(get(input,"capacity",60)),hundred=ExactQ.of(100);
        if(!capacity.positive())throw new IllegalArgumentException("Nonpositive battery capacity");
        ExactQ zero=ExactQ.of(0),sixty=ExactQ.of(60),origin=ExactQ.of(get(input,"absolute_begin",0));
        ExactQ horizon=ExactQ.of(get(input,"absolute_end",0)).sub(origin),clock=zero;
        if(horizon.compareTo(zero)<0)throw new IllegalArgumentException("Exact physical clock reversed");
        List<?> jobs=values(input.get("jobs"));int count=jobs.size();double[] powers=array(input.get("powers"));
        ExactQ[] remaining=new ExactQ[count],received=new ExactQ[count],rate=new ExactQ[count],started=new ExactQ[count],finishedAt=new ExactQ[count],soc=new ExactQ[count];
        double[] finishes=new double[count],absolute=new double[count],dispatch=new double[count],residual=new double[count],delivered=new double[count],services=new double[count];
        Arrays.fill(finishes,-1);Arrays.fill(absolute,-1);Arrays.fill(dispatch,-1);
        int[] port=new int[count],owner=new int[powers.length];Arrays.fill(port,-1);Arrays.fill(owner,-1);
        java.util.ArrayDeque<Integer> waiting=new java.util.ArrayDeque<>();
        List<Map<String,Object>> events=new ArrayList<>();
        ExactQ eta=ExactQ.of(get(input,"efficiency",.9)),aggregate=ExactQ.of(get(input,"aggregate",0));
        for(int j=0;j<count;j++){
            Map<?,?> job=(Map<?,?>)jobs.get(j);String text=String.valueOf(job.get("remaining_q"));
            remaining[j]=text.equals("null")||text.isEmpty()?ExactQ.of(get(job,"energy",0)):ExactQ.parse(text);received[j]=zero;
            String socText=String.valueOf(job.get("soc_q"));soc[j]=socText.equals("null")||socText.isEmpty()?ExactQ.of(get(job,"soc",0)):ExactQ.parse(socText);
            if(remaining[j].compareTo(zero)<0)throw new IllegalArgumentException("Negative exact energy");
            if(job.containsKey("port")){
                int p=((Number)job.get("port")).intValue();if(owner[p]>=0)throw new IllegalArgumentException("Duplicate owned port");
                port[j]=p;owner[p]=j;started[j]=zero;
            }else waiting.add(j);
        }
        while(clock.compareTo(horizon)<0){
            while(!waiting.isEmpty()){
                int p=-1;for(int k=0;k<powers.length;k++)if(owner[k]<0&&powers[k]>0&&(p<0||powers[k]>powers[p]))p=k;
                if(p<0)break;int j=waiting.remove();owner[p]=j;port[j]=p;started[j]=clock;
                events.add(Map.of("kind","start","job",j,"at",origin.add(clock).value(),"port",p));
                if(!remaining[j].positive()){
                    finishedAt[j]=clock;finishes[j]=clock.value();absolute[j]=origin.add(clock).value();dispatch[j]=origin.add(clock).ceiling();owner[p]=-1;
                    events.add(Map.of("kind","finish","job",j,"at",absolute[j],"port",p));
                }
            }
            ExactQ demand=zero;
            for(int j=0;j<count;j++){
                int phase=0;for(int k=0;k<marks.length;k++)if(soc[j].compareTo(ExactQ.of(marks[k]))>=0)phase=k;
                ExactQ limit=ExactQ.of(get((Map<?,?>)jobs.get(j),"max_kw",0)).mul(ExactQ.of(factors[phase]));
                rate[j]=port[j]>=0&&owner[port[j]]==j&&remaining[j].positive()?qmin(ExactQ.of(powers[port[j]]),limit):zero;
                demand=demand.add(rate[j]);
            }
            if(!demand.positive())break;
            ExactQ scale=demand.compareTo(aggregate)>0?aggregate.div(demand):ExactQ.of(1),interval=horizon.sub(clock);boolean flowing=false;
            for(int j=0;j<count;j++){
                rate[j]=rate[j].mul(scale).mul(eta).div(sixty);
                if(rate[j].positive()){flowing=true;interval=qmin(interval,remaining[j].div(rate[j]));
                    for(double mark:marks){ExactQ boundary=ExactQ.of(mark);if(boundary.compareTo(soc[j])>0)interval=qmin(interval,boundary.sub(soc[j]).mul(capacity).div(hundred).div(rate[j]));}
                }
            }
            if(!flowing||!interval.positive())break;clock=clock.add(interval);
            for(int j=0;j<count;j++)if(rate[j].positive()){
                ExactQ energy=qmin(remaining[j],rate[j].mul(interval));remaining[j]=remaining[j].sub(energy);received[j]=received[j].add(energy);soc[j]=soc[j].add(energy.mul(hundred).div(capacity));
                if(!remaining[j].positive()){
                    finishedAt[j]=clock;finishes[j]=clock.value();absolute[j]=origin.add(clock).value();dispatch[j]=origin.add(clock).ceiling();owner[port[j]]=-1;
                    events.add(Map.of("kind","finish","job",j,"at",absolute[j],"port",port[j]));
                }
            }
        }
        String[] states=new String[count],socStates=new String[count];double[] socValues=new double[count];
        for(int j=0;j<count;j++){
            residual[j]=remaining[j].value();delivered[j]=received[j].value();states[j]=remaining[j].toString();socStates[j]=soc[j].toString();socValues[j]=soc[j].value();
            if(started[j]!=null){ExactQ end=finishedAt[j]!=null?finishedAt[j]:horizon;services[j]=end.sub(started[j]).value();}
            if(remaining[j].positive()&&residual[j]==0)throw new IllegalArgumentException("Unrepresentable positive energy");
        }
        return new ExactOwnedResult(residual,delivered,finishes,absolute,dispatch,states,services,events,socStates,socValues);
    }
    private static IMap<String,Object> exactOwned(Map<?,?> input) {
        ExactOwnedResult value=exactOwnedData(input);
        IList<Object> states=GamaListFactory.create(Types.NO_TYPE);for(String state:value.states())states.add(state);
        IMap<String,Object> out=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);
        out.put("remaining",list(value.remaining()));out.put("remaining_q",states);out.put("delivered",list(value.delivered()));out.put("finishes",list(value.finishes()));out.put("finishes_absolute",list(value.absolute()));out.put("dispatch_at",list(value.dispatch()));out.put("state_audit",GamaListFactory.create(Types.NO_TYPE));out.put("services",list(value.services()));
        IList<Object> events=GamaListFactory.create(Types.NO_TYPE);for(Map<String,Object> event:value.events())events.add(record(event));out.put("events",events);IList<Object> socStates=GamaListFactory.create(Types.NO_TYPE);for(String state:value.socStates())socStates.add(state);out.put("soc_q",socStates);out.put("soc",list(value.socValues()));return out;
    }

}
