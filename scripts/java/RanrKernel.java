package evstation.ranrkernel;

import java.util.*;
import msi.gama.runtime.IScope;
import msi.gama.util.*;
import msi.gaml.types.*;
import msi.gama.precompiler.GamlAnnotations.operator;
import msi.gaml.operators.Containers;

/** Experimental GAMA operator. It is not an independent simulator or fitness evaluator. */
public final class RanrKernel {
    public static IMap<String,Object> route(IScope scope,IMap<String,Object> input) {return MotorcarRouting.apply(scope,input);}
    public static Integer utf8Bytes(IScope scope, IMap<String,Object> input) {
        String payload = (String) input.get("payload");
        return payload.getBytes(java.nio.charset.StandardCharsets.UTF_8).length;
    }
    public static IMap<String,Object> fleet(IScope scope,IMap<String,Object> input) { return gamaMap(VinfastInfrastructure.fleet(input)); }
    public static IMap<String,Object> robot(IScope scope,IMap<String,Object> input) { return gamaMap(VinfastInfrastructure.robot(input)); }
    private static volatile java.net.http.HttpClient EXTERNAL_HTTP = null;
    private static java.net.http.HttpClient externalHttp() {
        java.net.http.HttpClient c = EXTERNAL_HTTP;
        if (c == null) {
            c = java.net.http.HttpClient.newBuilder()
                .connectTimeout(java.time.Duration.ofSeconds(10))
                .version(java.net.http.HttpClient.Version.HTTP_1_1)
                .build();
            EXTERNAL_HTTP = c;
        }
        return c;
    }
    private static String toJsonValue(Object v) {
        if (v == null) return "null";
        if (v instanceof Boolean) return ((Boolean) v) ? "true" : "false";
        if (v instanceof Number) {
            double d = ((Number) v).doubleValue();
            if (!Double.isFinite(d)) return "0.0";
            if (v instanceof Integer || v instanceof Long) return String.valueOf(((Number) v).longValue());
            return Double.toString(d);
        }
        if (v instanceof Map) {
            StringBuilder sb = new StringBuilder("{");
            boolean first = true;
            for (Map.Entry<?,?> e : ((Map<?,?>) v).entrySet()) {
                if (!first) sb.append(',');
                first = false;
                sb.append(toJsonValue(String.valueOf(e.getKey()))).append(':').append(toJsonValue(e.getValue()));
            }
            return sb.append('}').toString();
        }
        if (v instanceof Iterable) {
            StringBuilder sb = new StringBuilder("[");
            boolean first = true;
            for (Object item : (Iterable<?>) v) {
                if (!first) sb.append(',');
                first = false;
                sb.append(toJsonValue(item));
            }
            return sb.append(']').toString();
        }
        String s = String.valueOf(v);
        StringBuilder sb = new StringBuilder("\"");
        for (int i = 0; i < s.length(); i++) {
            char ch = s.charAt(i);
            if (ch == '"' || ch == '\\') sb.append('\\').append(ch);
            else if (ch == '\n') sb.append("\\n");
            else if (ch == '\r') sb.append("\\r");
            else if (ch == '\t') sb.append("\\t");
            else sb.append(ch);
        }
        return sb.append('"').toString();
    }
    public static IMap<String,Object> externalDecide(IScope scope, IMap<String,Object> input) {
        IMap<String,Object> out = GamaMapFactory.create(Types.STRING, Types.NO_TYPE);
        String endpoint = String.valueOf(input.get("endpoint"));
        if (endpoint == null || endpoint.isEmpty() || "null".equals(endpoint)) {
            throw new IllegalArgumentException("ranr_kernel_external_decide requires non-empty endpoint");
        }
        String url = endpoint.endsWith("/") ? endpoint + "decide" : endpoint + "/decide";
        String body = toJsonValue(input.get("payload"));
        try {
            java.net.http.HttpRequest req = java.net.http.HttpRequest.newBuilder()
                .uri(java.net.URI.create(url))
                .header("Content-Type", "application/json")
                .timeout(java.time.Duration.ofSeconds(60))
                .POST(java.net.http.HttpRequest.BodyPublishers.ofString(body, java.nio.charset.StandardCharsets.UTF_8))
                .build();
            java.net.http.HttpResponse<String> resp = externalHttp().send(req, java.net.http.HttpResponse.BodyHandlers.ofString(java.nio.charset.StandardCharsets.UTF_8));
            if (resp.statusCode() != 200) {
                throw new IllegalStateException("External benchmark bridge HTTP " + resp.statusCode() + ": " + resp.body());
            }
            String txt = resp.body();
            java.util.regex.Matcher mSid = java.util.regex.Pattern.compile("\"selected_sid\"\\s*:\\s*(-?\\d+)").matcher(txt);
            int sid = mSid.find() ? Integer.parseInt(mSid.group(1)) : -1;
            java.util.regex.Matcher mRt = java.util.regex.Pattern.compile("\"runtime_ms\"\\s*:\\s*([0-9.eE+-]+)").matcher(txt);
            double rt = mRt.find() ? Double.parseDouble(mRt.group(1)) : 0.0;
            out.put("selected_sid", sid);
            out.put("runtime_ms", rt);
            return out;
        } catch (Exception e) {
            throw new RuntimeException("External benchmark bridge call failed: " + e.getMessage(), e);
        }
    }
    private static IMap<String,Object> gamaMap(Map<?,?> source) {
        IMap<String,Object> result=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);
        source.forEach((k,v)->result.put(String.valueOf(k),gamaValue(v)));return result;
    }
    private static Object gamaValue(Object v) {
        if(v instanceof Map) return gamaMap((Map<?,?>)v);
        if(v instanceof List) { IList<Object> result=GamaListFactory.create(Types.NO_TYPE);for(Object x:(List<?>)v)result.add(gamaValue(x));return result; }
        return v;
    }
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
        double clock=0;int iterations=0,nextArrival=0,unfinishedCount=0,energyCount=0,unstartedCount=0;boolean terminal=false;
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
            for(int j=0;j<n;j++){if(finishes[j]<0.0)unfinishedCount++;if(remaining[j]>1e-9)energyCount++;if(starts[j]<0.0 && finishes[j]<0.0)unstartedCount++;}
            terminal=n==0;
        }
        boolean isAllIdleAtClock() {
            if(ready.size>0)return false;
            for(int p=0;p<ports;p++)if(owner[p]>=0 || freeAfter[p]>clock+1e-9)return false;
            return true;
        }
        boolean stepTo(double boundary,int requireFinishIdx) {
            if(terminal || clock>=Math.min(until,boundary)-1e-10 || iterations>=100000)return false;
            if(requireFinishIdx==-1 && unstartedCount==0){terminal=true;return false;}
            if(requireFinishIdx>=0 && unstartedCount==0 && finishes[requireFinishIdx]>=0.0){terminal=true;return false;}
            iterations++;
            for(int j:cancellable)if(finishes[j]<0.0 && clock>=stop[j]-1e-9) {
                if(starts[j]<0.0)unstartedCount--;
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
                ready.poll();starts[j]=clock;unstartedCount--;
                if(remaining[j]==0.0){finishes[j]=clock;unfinishedCount--;}else owner[selected]=j;
            }
            if(requireFinishIdx==-1 && unstartedCount==0){terminal=true;return false;}
            if(requireFinishIdx>=0 && unstartedCount==0 && finishes[requireFinishIdx]>=0.0){terminal=true;return false;}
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
                    for(double b:taperSoc)if(b>soc[j]+1e-7)interval=Math.min(interval,60.0*(b-soc[j])*get(map(jobs.get(j)),"capacity",capacity)/(100.0*eta*rate));}
            }
            if(!future || interval<=0.0){terminal=true;return false;}
            interval=Math.min(interval,boundary-clock);
            for(int p=0;p<ports;p++) {
                int j=owner[p];if(j<0)continue;
                double delivered=Math.min(remaining[j],eta*rates[p]*interval/60.0),before=remaining[j];remaining[j]-=delivered;
                if(before>1e-9 && remaining[j]<=1e-9)energyCount--;
                received[j]+=delivered;soc[j]+=100.0*delivered/get(map(jobs.get(j)),"capacity",capacity);
                if(remaining[j]==0.0 || (energy[j]>1e-9 && remaining[j]<=1e-9)) {
                    finishes[j]=clock+interval;unfinishedCount--;owner[p]=-1;
                    freeAfter[p]=physical?clock+interval:tick*Math.ceil((clock+interval)/tick-1e-10);
                    if(!physical && freeAfter[p]<=clock)freeAfter[p]=tick*(Math.floor(clock/tick)+1.0);
                }
            }
            clock+=interval;if(energyCount==0 && unfinishedCount==0)terminal=true;
            return true;
        }
        /** Left limit: integrate to the fork, defer cancellations/arrivals there. */
        void advance(double boundary) {
            while(stepTo(boundary,-2)){}
        }
        double waitFor(int j) {
            return starts[j]>=0.0?Math.max(0.0,starts[j]-at[j]):Math.max(0.0,(finishes[j]>=0.0?finishes[j]:Math.min(until,clock))-at[j]);
        }
        double serviceFor(int j) {
            return finishes[j]>=0.0?Math.max(0.0,finishes[j]-starts[j]):(starts[j]>=0.0?Math.max(0.0,clock-starts[j]):0.0);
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
            copy.energyCount=energyCount+(copy.energy[index]>1e-9?1:0);copy.unstartedCount=unstartedCount+1;copy.terminal=false;
            return copy;
        }
        Schedule finish() {
            advance(until);double[] waits=new double[n],services=new double[n];boolean cleared=true;double total=0;
            for(int j=0;j<n;j++) {
                if(finishes[j]<0.0 || remaining[j]>1e-9 || (energy[j]<=1e-9 && remaining[j]>0.0))cleared=false;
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
            if(shared.unstartedCount==0) {
                while(with.stepTo(until,index)){}
            } else {
                while(!shared.terminal || !with.terminal) {
                    if(with.finishes[index]>=0.0 && Math.abs(shared.clock-with.clock)<=1e-10
                        && shared.isAllIdleAtClock() && with.isAllIdleAtClock() && shared.nextArrival+1==with.nextArrival) break;
                    if(!shared.terminal && (with.terminal || shared.clock<=with.clock)) shared.stepTo(until,-1);
                    else if(!with.terminal) with.stepTo(until,index);
                    else break;
                }
            }
            if(shared.iterations<100000 && with.iterations<100000) {
                double[] bw=new double[shared.n],bs=new double[shared.n],iw=new double[with.n],is=new double[with.n];
                double bt=0,it=0;
                for(int j=0;j<shared.n;j++) {
                    int jIns=j<index?j:j+1;
                    if(shared.starts[j]<0.0 && shared.finishes[j]<0.0 && with.starts[jIns]<0.0 && with.finishes[jIns]<0.0)continue;
                    bw[j]=shared.waitFor(j);bs[j]=shared.serviceFor(j);bt+=bw[j];
                    iw[jIns]=with.waitFor(jIns);is[jIns]=with.serviceFor(jIns);it+=iw[jIns];
                }
                iw[index]=with.waitFor(index);is[index]=with.serviceFor(index);it+=iw[index];
                Schedule baseline=new Schedule(shared.starts,shared.finishes,shared.received,shared.remaining,bs,bw,bt,shared.clock,true,shared.iterations);
                Schedule candidate=new Schedule(with.starts,with.finishes,with.received,with.remaining,is,iw,it,with.clock,true,with.iterations);
                return new ForkedPair(baseline,candidate,index,sharedIterations,false);
            }
        }
        return new ForkedPair(scheduleRaw(tick,eta,capacity,powers,jobs,aggregate,until,taperSoc,taperFactors,physical),
            scheduleRaw(tick,eta,capacity,powers,inserted,aggregate,until,taperSoc,taperFactors,physical),index,0,true);
    }
    private static Shadow[] shadowPair(IScope scope,Map<?,?> snapshot,double[] releases,List<?> jobs,Map<String,Object> probe,IMap<String,Object> payload) {
        if(snapshot.containsKey("robot_state")){
            List<Map<String,Object>> with=new ArrayList<>();for(Object j:jobs)with.add((Map<String,Object>)j);with.add(probe);with.sort(Comparator.comparingDouble(j->get(j,"at",0)));
            return new Shadow[]{shadow(scope,snapshot,releases,jobs,payload),shadow(scope,snapshot,releases,with,payload)};
        }
        double[] powers=array(snapshot.get("powers"));List<Object> all=new ArrayList<>();
        if(snapshot.containsKey("busy"))all.addAll(values(snapshot.get("busy")));
        else for(int p=0;p<powers.length;p++)if(releases[p]>1e-9){Map<String,Object> busy=new LinkedHashMap<>();
            busy.put("port",p);busy.put("at",0.0);busy.put("energy",get(payload,"efficiency",.9)*powers[p]*releases[p]/60.0);busy.put("max_kw",powers[p]);all.add(busy);}
        int offset=all.size();all.addAll(jobs);
        ForkedPair pair=pairedSchedule(get(payload,"step",60)/60.0,get(payload,"efficiency",.9),get(payload,"capacity",18.64),powers,all,probe,offset,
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
        if(snapshot.containsKey("robot_state")) {
            Map<String,Object> output=VinfastInfrastructure.robot(Map.of("action","shadow","state",snapshot.get("robot_state"),"jobs",sourceJobs,"resolutions",(map(payload.get("observation")).containsKey("resolutions")?map(payload.get("observation")).get("resolutions"):Collections.emptyList())));
            return new Shadow(array(output.get("waits")),array(output.get("services")),get(output,"total",0));
        }
        double[] powers=array(snapshot.get("powers"));List<Object> backlog=new ArrayList<>();
        if(snapshot.containsKey("busy"))backlog.addAll(values(snapshot.get("busy")));
        else for(int p=0;p<powers.length;p++)if(releases[p]>1e-9) {
            Map<String,Object> job=new LinkedHashMap<>();
            job.put("port",p);job.put("at",0.0);job.put("energy",get(payload,"efficiency",.9)*powers[p]*releases[p]/60.0);
            job.put("max_kw",powers[p]);backlog.add(job);
        }
        int offset=backlog.size();backlog.addAll(sourceJobs);
        Schedule result=scheduleRaw(get(payload,"step",60)/60.0,get(payload,"efficiency",.9),get(payload,"capacity",18.64),
            powers,backlog,get(snapshot,"aggregate_kw",sum(scope,powers)),1e6,
            array(payload.get("taper_soc")),array(payload.get("taper_factors")),Boolean.TRUE.equals(payload.get("physical_forecast_clearance")));
        double[] waits=Arrays.copyOfRange(result.waits,offset,result.waits.length);
        double[] services=Arrays.copyOfRange(result.services,offset,result.services.length);
        return new Shadow(waits,services,sum(scope,waits));
    }

    @operator(value={"ranr_kernel_estimate"}, can_be_const=false,
              type=IType.MAP,index_type=IType.STRING,content_type=IType.NONE)
    public static IMap<String,Object> estimate(IScope scope,IMap<String,Object> payload) {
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
        for(int sample=0;sample<samples;sample++) {
            Map<?,?> snapshot=supplied;
            if("prior".equals(snapshot.get("source"))) {
                List<?> pool=priors.containsKey(sid)?values(priors.get(sid)):Collections.emptyList();
                if(!pool.isEmpty()) {
                    IMap<String,Object> current=record(map(pool.get(Math.min(pool.size()-1,(int)(uniform(seed,320,entity,sample)*pool.size())))));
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
            for(Object item:snapshot.containsKey("robot_state")?Collections.emptyList():values(snapshot.get("queue"))) {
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
                entry.put("soc",get(job,"soc",0));entry.put("capacity",get(job,"capacity",18.64));entry.put("service_until",until);entry.put("probe",false);jobs.add(entry);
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
                    jobs.add(profiled(job,arrival(job.get("sid"),get(job,"at",0)-origin,job.get("energy"),job.get("max_kw"),get(job,"service_until",1e100)-origin)));
                }
            }
            IMap<String,Object> probe=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);
            probe.put("capacity",get(request,"capacity",18.64));probe.put("soc",get(request,"soc",0));probe.put("at",arrival);probe.put("energy",request.get("energy"));probe.put("max_kw",request.get("max_kw"));
            probe.put("service_until",1e100);probe.put("probe",true);
            IList<IMap<String,Object>> withProbe=GamaListFactory.create(Types.MAP);withProbe.addAll(jobs);withProbe.add(probe);
            withProbe.sort(Comparator.comparingDouble(row->get(row,"at",0)));int probeIndex=withProbe.indexOf(probe);
            long insertedStart=System.nanoTime();
            double waiting,nominal,extVal;
            if(Boolean.TRUE.equals(payload.get("incremental_externality")) && !method.equals("No-Prediction") && snapshot.containsKey("robot_state")) {
                long pairedStart=System.nanoTime();
                List<?> res=observation.containsKey("resolutions")?values(observation.get("resolutions")):Collections.emptyList();
                Map<String,Object> pair=VinfastInfrastructure.shadowPair(map(snapshot.get("robot_state")),jobs,probe,res,1e6);
                long elapsed=System.nanoTime()-pairedStart;externalNanos+=elapsed;pairedNanos+=System.nanoTime()-insertedStart;
                queueCalls+=2;
                waiting=get(pair,"probe_wait",0);nominal=get(pair,"probe_service",0);extVal=get(pair,"externality",0);
            } else {
                Shadow inserted,baseline=null;
                if(Boolean.TRUE.equals(payload.get("incremental_externality")) && !method.equals("No-Prediction")) {
                    long pairedStart=System.nanoTime();
                    Shadow[] pair=shadowPair(scope,snapshot,releases,jobs,probe,payload);baseline=pair[0];inserted=pair[1];
                    externalNanos+=System.nanoTime()-pairedStart;
                } else inserted=shadow(scope,snapshot,releases,withProbe,payload);
                pairedNanos+=System.nanoTime()-insertedStart;
                queueCalls++;
                waiting=inserted.waits[probeIndex];nominal=inserted.services[probeIndex];
                if(method.equals("No-Prediction"))extVal=0.0;
                else {
                    boolean separateBaseline=baseline==null;long start=System.nanoTime();if(separateBaseline)baseline=shadow(scope,snapshot,releases,jobs,payload);queueCalls++;
                    extVal=inserted.total-waiting-baseline.total;long elapsed=System.nanoTime()-start;externalNanos+=elapsed;if(separateBaseline)pairedNanos+=elapsed;
                }
            }
            waits[sample]=waiting;if(waiting>5.0)congested++;
            double maxPower=powers[0];for(double v:powers)maxPower=Math.max(maxPower,v);
            charges[sample]=nominal>0.0?nominal:60.0*get(request,"energy",0)/(efficiency*Math.max(1e-9,Math.min(maxPower,get(request,"max_kw",0))));
            double[] energies=new double[jobs.size()];for(int j=0;j<jobs.size();j++)energies[j]=get(jobs.get(j),"energy",0);
            workloads[sample]=sum(scope,energies);
            externalities[sample]=extVal;
        }
        double meanWait=mean(scope,waits);double[] squared=new double[samples];
        for(int i=0;i<samples;i++)squared[i]=Math.pow(waits[i]-meanWait,2.0);
        double spread=Math.sqrt(mean(scope,squared));
        double age="prior".equals(supplied.get("source"))?get(payload,"ttl",180):Math.max(0.0,get(observation,"at",0)-get(supplied,"issued",0));
        IMap<String,Object> result=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);
        result.put("mean",meanWait);result.put("raw_mean",meanWait);result.put("charge",mean(scope,charges));
        result.put("workload_kwh",mean(scope,workloads));result.put("congestion_probability",(double)congested/samples);
        result.put("p95",quantile(waits,.95));result.put("externality",mean(scope,externalities));result.put("raw_externality",mean(scope,externalities));
        boolean useAgePenalty=!Boolean.FALSE.equals(payload.get("age_penalty"));
        result.put("uncertainty",useAgePenalty?(spread+Math.min(age,get(payload,"ttl",180))):spread);
        result.put("source",method.equals("No-Prediction")?"snapshot_fifo_zero":supplied.get("source"));
        IMap<String,Object> output=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);
        output.put("result",result);output.put("queue_calls",queueCalls);output.put("future_calls",futureCalls);
        output.put("generations",generations);output.put("paired_schedule_ms",pairedNanos/1e6);output.put("externality_ms",externalNanos/1e6);return output;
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

    private static IMap<String,Object> profiled(Map<?,?> profile,IMap<String,Object> job) {
        for(String key:List.of("capacity","soc","vehicle_model","token"))if(profile.containsKey(key))job.put(key,profile.get(key));return job;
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
                    arrivals.add(profiled(cohort,arrival(chosen,absolute,cohort.containsKey("energy_by_station")?values(cohort.get("energy_by_station")).get(chosen):cohort.get("energy"),cohort.get("max_kw"),1e100)));
            }
        }
        double[] marks=array(observation.get("watermarks")),rates=array(observation.get("rates"));
        for(String stream:new String[]{"unseen_foreground","background"})for(int issuer=0;issuer<rates.length;issuer++) {
            if(Boolean.TRUE.equals(input.get("no_background_demand")) && stream.equals("background"))continue;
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
                    arrivals.add(profiled(context,arrival(chosen,absolute,context.containsKey("energy_by_station")?values(context.get("energy_by_station")).get(chosen):context.get("energy"),context.get("max_kw"),1e100)));
            }
        }
        if(observation.containsKey("resolutions"))for(Object item:values(observation.get("resolutions"))) {
            Map<?,?> resolution=map(item);
            double at=get(resolution,"arrival_at",get(resolution,"at",0));
            if(("arrived".equals(resolution.get("status")) || resolution.containsKey("arrival_at")) && resolution.containsKey("energy") && at>origin && at<=now) {
                double until=get(resolution,"service_until",1e100);
                if("cancelled".equals(resolution.get("status")))until=Math.min(until,get(resolution,"at",0));
                arrivals.add(profiled(resolution,arrival(resolution.get("source"),at,resolution.get("energy"),resolution.get("max_kw"),until)));
            }
        }
        arrivals.sort(Comparator.comparingDouble(row->get(row,"at",0)));
        return arrivals;
    }

    @operator(value={"ranr_kernel_schedule"}, can_be_const=false,
              type=IType.MAP, index_type=IType.STRING, content_type=IType.NONE)
    public static IMap<String,Object> schedule(IScope scope, IMap<String,Object> input) {
        Schedule value=scheduleRaw(get(input,"step",60)/60.0,get(input,"efficiency",.9),get(input,"capacity",18.64),
            array(input.get("powers")),values(input.get("jobs")),get(input,"aggregate",0),get(input,"until",0),
            array(input.get("taper_soc")),array(input.get("taper_factors")),Boolean.TRUE.equals(input.get("physical_clearance")));
        IMap<String,Object> result=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);
        result.put("starts",list(value.starts));result.put("finishes",list(value.finishes));result.put("delivered",list(value.received));
        result.put("remaining",list(value.remaining));result.put("services",list(value.services));result.put("nominal_services",list(value.services));
        result.put("waits",list(value.waits));result.put("total",value.total);result.put("cleared",value.cleared);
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
        for(int j=0;j<n;j++){if(finishes[j]<0.0)unfinishedCount++;if(remaining[j]>1e-9)energyCount++;}
        ReadyQueue ready=new ReadyQueue(n);double[] rates=new double[ports];
        while(n>0 && clock<until-1e-10 && iterations<100000) {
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
                        interval=Math.min(interval,60.0*(boundary-soc[j])*get(map(jobs.get(j)),"capacity",capacity)/(100.0*eta*rate));
                }
            }
            if(!future || interval<=0.0) break;
            for(int p=0;p<ports;p++) {
                int j=owner[p]; if(j<0) continue;
                double delivered=Math.min(remaining[j],eta*rates[p]*interval/60.0);
                double before=remaining[j];remaining[j]-=delivered;
                if(before>1e-9 && remaining[j]<=1e-9)energyCount--;
                received[j]+=delivered;soc[j]+=100.0*delivered/get(map(jobs.get(j)),"capacity",capacity);
                if(remaining[j]==0.0 || (energy[j]>1e-9 && remaining[j]<=1e-9)) {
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
            if(finishes[j]<0.0 || remaining[j]>1e-9 || (energy[j]<=1e-9 && remaining[j]>0.0)) cleared=false;
            waits[j]=starts[j]>=0.0?Math.max(0.0,starts[j]-at[j]):Math.max(0.0,(finishes[j]>=0.0?finishes[j]:Math.min(until,clock))-at[j]);
            services[j]=finishes[j]>=0.0?Math.max(0.0,finishes[j]-starts[j]):(starts[j]>=0.0?Math.max(0.0,clock-starts[j]):0.0);
            total+=waits[j];
        }
        return new Schedule(starts,finishes,received,remaining,services,waits,total,clock,cleared,iterations);
    }
}

/** Simulation-owned deterministic road planner. No static mutable cross-run cache. */
final class MotorcarRouting {
    private static final String ENGINE="ranr_motorcar_routing_v2";
    private static final String HISTORY="ranr_motorcar_turn_state_v2";
    private static final String RECORDED_PATH="ranr_motorcar_recorded_path";
    private static final String RECORDED_INDEX="ranr_motorcar_recorded_index";
    private static final class Rule {
        final Set<Integer> next; final boolean only;
        Rule(Map r) { next=new HashSet<>(); for(Object x:(List)r.get("next"))next.add(((Number)x).intValue());only=(Boolean)r.get("only"); }
    }
    private static final class Trie {
        final Map<Integer,Integer> children=new HashMap<>();final List<Rule> rules=new ArrayList<>();final List<Integer> prefix=new ArrayList<>();int fail;
    }
    private static final class Arc {
        int id,from,to; String way,osmSource,osmTarget; double weight; msi.gama.metamodel.agent.IAgent agent;
    }
    private static final class Tree {
        final Map<Long,Double> distance=new HashMap<>();final Map<Long,Long> parent=new HashMap<>();final Map<Long,Integer> edge=new HashMap<>();final Map<Integer,Long> best=new HashMap<>();
    }
    private static final class Via {
        final String id,way; final boolean only; final Set<String> from,to,nodes;
        Via(Map row) {
            id=String.valueOf(row.get("id"));way=String.valueOf(row.get("via_way"));only=(Boolean)row.get("only");
            from=strings(row.get("from_ways"));to=strings(row.get("to_ways"));nodes=strings(row.get("entry_nodes"));
            if(from.contains(way)||to.contains(way))throw new IllegalArgumentException("Repeated from/via/to role requires a separately verified profile");
        }
        private static Set<String> strings(Object values) {Set<String> result=new HashSet<>();for(Object v:(List)values)result.add(String.valueOf(v));return result;}
    }
    private record State(int incoming,java.math.BigInteger pending) {}
    private static final class Engine {
        final msi.gama.util.graph.IGraph graph;
        final List<msi.gama.metamodel.agent.IAgent> vertices=new ArrayList<>();
        final IdentityHashMap<Object,Integer> vertexIndex=new IdentityHashMap<>();
        final List<List<Arc>> outgoing=new ArrayList<>();final Arc[] arcs;
        final Map<Integer,List<Rule>> nodeRules=new HashMap<>();final List<Via> vias=new ArrayList<>();
        final Map<Integer,List<Integer>> entries=new HashMap<>();
        final Map<Integer,Map<String,java.math.BigInteger>> entryMasks=new HashMap<>();
        final Map<java.math.BigInteger,String> maskWay=new HashMap<>();
        final Set<Integer> relevant=new HashSet<>();final List<State> states=new ArrayList<>();final Map<State,Integer> stateIndex=new HashMap<>();
        final LinkedHashMap<Long,Tree> trees=new LinkedHashMap<>(8,.75f,true) {
            @Override protected boolean removeEldestEntry(Map.Entry<Long,Tree> e) {return size()>4;}
        };
        Engine(msi.gama.util.graph.IGraph g,Map policy) {
            if(!"motorcar-road-profile-v2-way-state".equals(policy.get("schema")))throw new IllegalArgumentException("Unsupported motorcar route policy schema");
            graph=g;List rows=(List)policy.get("arcs");arcs=new Arc[rows.size()];
            for(Object v:g.getVertices()) {vertexIndex.put(v,vertices.size());vertices.add((msi.gama.metamodel.agent.IAgent)v);outgoing.add(new ArrayList<>());}
            for(Object object:g.getEdges()) {
                var agent=(msi.gama.metamodel.agent.IAgent)object;int id=((Number)agent.getAttribute("ranr_route_arc")).intValue();
                if(id<0||id>=arcs.length||arcs[id]!=null)throw new IllegalArgumentException("Motorcar arc identity mismatch");
                Map row=(Map)rows.get(id);Arc a=new Arc();a.id=id;a.agent=agent;a.from=vertexIndex.get(g.getEdgeSource(object));a.to=vertexIndex.get(g.getEdgeTarget(object));a.weight=g.getEdgeWeight(object);
                a.way=String.valueOf(row.get("way"));a.osmSource=String.valueOf(row.get("source"));a.osmTarget=String.valueOf(row.get("target"));
                if(!(a.weight>0.0)||!Double.isFinite(a.weight))throw new IllegalArgumentException("Invalid motorcar arc length");
                arcs[id]=a;outgoing.get(a.from).add(a);
            }
            for(Arc a:arcs)if(a==null)throw new IllegalArgumentException("Missing motorcar arc");
            for(List<Arc> xs:outgoing)xs.sort(Comparator.comparingInt(a->a.id));
            for(Object value:(List)policy.get("turn_rules")) {
                Map row=(Map)value;List prefix=(List)row.get("prefix");if(prefix.size()!=1)throw new IllegalArgumentException("Via-way rules must retain way context, not edge prefixes");
                int incoming=((Number)prefix.get(0)).intValue();nodeRules.computeIfAbsent(incoming,k->new ArrayList<>()).add(new Rule(row));relevant.add(incoming);
            }
            List<Map> viaRows=new ArrayList<>((List)policy.get("via_rules"));viaRows.sort(Comparator.comparing(r->new java.math.BigInteger(String.valueOf(r.get("id")))));
            for(Map row:viaRows)vias.add(new Via(row));
            for(Arc a:arcs) {
                for(int i=0;i<vias.size();i++) {
                    Via v=vias.get(i);
                    if(v.from.contains(a.way)&&v.nodes.contains(a.osmTarget)) {
                        entries.computeIfAbsent(a.id,k->new ArrayList<>()).add(i);relevant.add(a.id);
                        Map<String,java.math.BigInteger> masks=entryMasks.computeIfAbsent(a.id,k->new HashMap<>());
                        masks.put(v.way,masks.getOrDefault(v.way,java.math.BigInteger.ZERO).setBit(i));
                    }
                }
            }
            Set<State> possible=new HashSet<>();possible.add(new State(-1,java.math.BigInteger.ZERO));
            for(int incoming:relevant)possible.add(new State(incoming,java.math.BigInteger.ZERO));
            for(var group:entryMasks.values())for(var e:group.entrySet()) {
                maskWay.put(e.getValue(),e.getKey());
                for(Arc a:arcs)if(a.way.equals(e.getKey()))possible.add(new State(relevant.contains(a.id)?a.id:-1,e.getValue()));
            }
            states.addAll(possible);states.sort(Comparator.comparing(State::pending).thenComparingInt(State::incoming));
            for(int i=0;i<states.size();i++)stateIndex.put(states.get(i),i);
            if(!states.get(0).equals(new State(-1,java.math.BigInteger.ZERO)))throw new IllegalStateException("Initial routing state must be canonical zero");
        }
        IList<msi.gama.metamodel.agent.IAgent> accessibleVertices() {
            int n=arcs.length,vCount=vertices.size();
            List<List<Integer>> adj=new ArrayList<>(n),radj=new ArrayList<>(n);
            for(int i=0;i<n;i++) {adj.add(new ArrayList<>());radj.add(new ArrayList<>());}
            for(Arc a:arcs) {
                for(Arc b:outgoing.get(a.to)) {
                    boolean ok=true;
                    for(Rule r:nodeRules.getOrDefault(a.id,List.of()))if(r.only!=r.next.contains(b.id)) {ok=false;break;}
                    if(ok) {adj.get(a.id).add(b.id);radj.get(b.id).add(a.id);}
                }
            }
            boolean[] vis=new boolean[n];int[] order=new int[n];int ordPos=0;
            int[] stNode=new int[n],stIdx=new int[n];
            for(int start=0;start<n;start++) {
                if(vis[start])continue;
                int top=0;vis[start]=true;stNode[top]=start;stIdx[top]=0;top++;
                while(top>0) {
                    int u=stNode[top-1],idx=stIdx[top-1];
                    List<Integer> nxt=adj.get(u);
                    if(idx<nxt.size()) {
                        stIdx[top-1]=idx+1;int w=nxt.get(idx);
                        if(!vis[w]) {vis[w]=true;stNode[top]=w;stIdx[top]=0;top++;}
                    } else {top--;order[ordPos++]=u;}
                }
            }
            Arrays.fill(vis,false);
            List<Integer> bestComp=Collections.emptyList();
            int[] stack=new int[n];
            for(int i=n-1;i>=0;i--) {
                int start=order[i];if(vis[start])continue;
                List<Integer> comp=new ArrayList<>();
                int top=0;vis[start]=true;stack[top++]=start;
                while(top>0) {
                    int u=stack[--top];comp.add(u);
                    for(int w:radj.get(u))if(!vis[w]) {vis[w]=true;stack[top++]=w;}
                }
                if(comp.size()>bestComp.size())bestComp=comp;
            }
            IList<msi.gama.metamodel.agent.IAgent> result=GamaListFactory.create(Types.AGENT);
            if(bestComp.size()<=1) {result.addAll(vertices);return result;}
            boolean[] fwd=new boolean[n],bwd=new boolean[n];
            ArrayDeque<Integer> q=new ArrayDeque<>();
            for(int a:bestComp) {fwd[a]=true;q.add(a);}
            while(!q.isEmpty()) {int u=q.poll();for(int w:adj.get(u))if(!fwd[w]) {fwd[w]=true;q.add(w);}}
            for(int a:bestComp) {bwd[a]=true;q.add(a);}
            while(!q.isEmpty()) {int u=q.poll();for(int w:radj.get(u))if(!bwd[w]) {bwd[w]=true;q.add(w);}}
            List<List<Integer>> incByV=new ArrayList<>(vCount),outByV=new ArrayList<>(vCount);
            for(int v=0;v<vCount;v++) {incByV.add(new ArrayList<>());outByV.add(new ArrayList<>());}
            for(Arc a:arcs) {incByV.get(a.to).add(a.id);outByV.get(a.from).add(a.id);}
            for(int v=0;v<vCount;v++) {
                boolean hasInc=false,hasOut=false,safe=true;
                for(int a:outByV.get(v))if(bwd[a]) {hasOut=true;break;}
                if(!hasOut)continue;
                for(int a:incByV.get(v))if(fwd[a]) {
                    hasInc=true;
                    boolean canExit=false;
                    for(int nxt:adj.get(a))if(bwd[nxt]) {canExit=true;break;}
                    if(!canExit) {safe=false;break;}
                }
                if(hasInc&&safe)result.add(vertices.get(v));
            }
            if(result.isEmpty())result.addAll(vertices);
            return result;
        }
        int advance(int state,int edge) {
            State s=states.get(state);Arc a=arcs[edge];
            for(Rule r:nodeRules.getOrDefault(s.incoming(),List.of()))if(r.only!=r.next.contains(edge))return -1;
            java.math.BigInteger carried=java.math.BigInteger.ZERO;
            if(s.pending().signum()!=0) {
                if(a.way.equals(maskWay.get(s.pending())))carried=s.pending();
                else {
                    java.math.BigInteger remaining=s.pending();
                    while(remaining.signum()!=0) {
                        int i=remaining.getLowestSetBit();Via v=vias.get(i);
                        if(v.only!=v.to.contains(a.way))return -1;
                        remaining=remaining.clearBit(i);
                    }
                }
            }
            for(int i:entries.getOrDefault(s.incoming(),List.of())) {
                Via v=vias.get(i);if(v.only&&!a.way.equals(v.way))return -1;
            }
            java.math.BigInteger entered=entryMasks.getOrDefault(s.incoming(),Map.of()).getOrDefault(a.way,java.math.BigInteger.ZERO);
            java.math.BigInteger pending=carried.or(entered);int incoming=relevant.contains(edge)?edge:-1;
            if(incoming<0&&pending.signum()==0)return 0;
            Integer next=stateIndex.get(new State(incoming,pending));
            if(next==null)throw new IllegalStateException("Unregistered persistent via-way state");return next;
        }
        IList<String> viaIds(int state) {
            IList<String> result=GamaListFactory.create(Types.STRING);java.math.BigInteger bits=states.get(state).pending();
            while(bits.signum()!=0) {int i=bits.getLowestSetBit();result.add(vias.get(i).id);bits=bits.clearBit(i);}return result;
        }
        String describe(int state) {return "incoming="+states.get(state).incoming()+" via_relations="+viaIds(state);}
        long key(int vertex,int state) {return ((long)state)*vertices.size()+vertex;}
        Tree tree(int source,int initial) {
            long root=key(source,initial);Tree cached=trees.get(root);if(cached!=null)return cached;
            Tree t=search(source,initial,null);trees.put(root,t);return t;
        }
        Tree search(int source,int initial,Integer target) {
            long root=key(source,initial);Tree t=new Tree();t.distance.put(root,0.0);
            record Item(long key,double distance) {}
            PriorityQueue<Item> queue=new PriorityQueue<>(Comparator.comparingDouble(Item::distance).thenComparingLong(Item::key));queue.add(new Item(root,0.0));
            while(!queue.isEmpty()) {
                Item item=queue.remove();long at=item.key();if(item.distance()!=t.distance.get(at))continue;
                int node=(int)(at%vertices.size()),state=(int)(at/vertices.size());t.best.putIfAbsent(node,at);
                if(target!=null&&node==target)break;
                for(Arc arc:outgoing.get(node)) {
                    int next=advance(state,arc.id);if(next<0)continue;long nk=key(arc.to,next);double nd=item.distance()+arc.weight;
                    if(nd<t.distance.getOrDefault(nk,Double.POSITIVE_INFINITY)) {
                        t.distance.put(nk,nd);t.parent.put(nk,at);t.edge.put(nk,arc.id);queue.add(new Item(nk,nd));
                    }
                }
            }
            return t;
        }
        record Route(msi.gama.util.path.IPath path,double distance) {}
        Route path(msi.gama.runtime.IScope scope,int source,int target,int state,boolean early) {
            if(source==target)return new Route(null,0.0);
            Tree t=early?search(source,state,target):tree(source,state);Long at=t.best.get(target);if(at==null)return new Route(null,-1.0);
            double distance=t.distance.get(at);LinkedList<Object> route=new LinkedList<>();long root=key(source,state);
            while(at!=root) {route.addFirst(arcs[t.edge.get(at)].agent);at=t.parent.get(at);}
            IList edges=GamaListFactory.create(Types.AGENT);edges.addAll(route);
            return new Route(msi.gama.util.path.PathFactory.newInstance(graph,vertices.get(source),vertices.get(target),edges),distance);
        }
    }
    private static Engine engine(IScope scope) {return (Engine)scope.getSimulation().getAttribute(ENGINE);}
    static void completed(IScope scope,msi.gama.metamodel.agent.IAgent v) {
        Engine e=engine(scope);if(e==null)return;
        var path=simtools.gaml.extensions.traffic.driving.DrivingSkill.getCurrentPath(v);
        int index=simtools.gaml.extensions.traffic.driving.DrivingSkill.getCurrentIndex(v);
        var target=simtools.gaml.extensions.traffic.driving.DrivingSkill.getCurrentTarget(v);
        if(path==null||index<0||target==null||!v.getLocation().equals(target.getLocation()))return;
        if(v.getAttribute(RECORDED_PATH)==path&&Objects.equals(v.getAttribute(RECORDED_INDEX),index))return;
        var road=(msi.gama.metamodel.agent.IAgent)path.getEdgeList().get(index);
        int edge=((Number)road.getAttribute("ranr_route_arc")).intValue();int state=v.getAttribute(HISTORY)==null?0:((Number)v.getAttribute(HISTORY)).intValue();
        int next=e.advance(state,edge);
        if(next<0) {
            String reason="Physical route violated a registered turn restriction: vehicle="+v.getName()+
                " mobility_id="+v.getAttribute("mobility_id")+" edge="+edge+" prefix="+e.describe(state)+" path_index="+index;
            var world=scope.getSimulation();
            // Prevent a known-invalid partial step from being retried at an
            // earlier physical clock in subsequent ticks. No completion receipt
            // is emitted: the managed session remains failed and preserves raw.
            for(var entry:Map.<String,Object>of("ranr_failed",true,"ranr_done",true,"ranr_error",reason).entrySet())
                if(world.getSpecies().getVar(entry.getKey())!=null)world.setDirectVarValue(scope,entry.getKey(),entry.getValue());
            throw msi.gama.runtime.exceptions.GamaRuntimeException.error(reason,scope);
        }
        v.setAttribute(HISTORY,next);v.setAttribute(RECORDED_PATH,path);v.setAttribute(RECORDED_INDEX,index);
    }
    private static int state(Engine e,msi.gama.metamodel.agent.IAgent v,Object origin) {
        int s=v==null||v.getAttribute(HISTORY)==null?0:((Number)v.getAttribute(HISTORY)).intValue();
        if(v!=null&&simtools.gaml.extensions.traffic.driving.DrivingSkill.getCurrentTarget(v)==origin&&!v.getLocation().equals(((msi.gama.metamodel.agent.IAgent)origin).getLocation())) {
            var road=simtools.gaml.extensions.traffic.driving.DrivingSkill.getCurrentRoad(v);
            if(road!=null) {int edge=((Number)road.getAttribute("ranr_route_arc")).intValue();s=e.advance(s,edge);if(s<0)throw new IllegalStateException("Pending physical road violates turn state");}
        }
        return s;
    }
    static IMap<String,Object> apply(IScope scope,IMap<String,Object> input) {
        IMap<String,Object> result=GamaMapFactory.create(Types.STRING,Types.NO_TYPE);String op=(String)input.get("op");
        if("configure".equals(op)) {
            if(engine(scope)!=null)throw new IllegalStateException("Motorcar graph is immutable for the registered simulation; start a fresh simulation to reconfigure");
            var graph=(msi.gama.util.graph.IGraph)input.get("graph");Engine e=new Engine(graph,(Map)input.get("policy"));scope.getSimulation().setAttribute(ENGINE,e);
            IList<msi.gama.metamodel.agent.IAgent> accessible=e.accessibleVertices();
            result.put("configured",true);result.put("arcs",e.arcs.length);result.put("states",e.states.size());
            result.put("accessible_nodes",accessible);result.put("accessible_node_count",accessible.size());return result;
        }
        Engine e=engine(scope);if(e==null)throw new IllegalStateException("Motorcar routing not configured");
        if(!Set.of("key","query","query_one","install","trace").contains(op))throw new IllegalArgumentException("Unknown motorcar routing operation");
        if(input.get("graph")!=null&&input.get("graph")!=e.graph)throw new IllegalArgumentException("Foreign graph cannot reuse motorcar cache");
        if("trace".equals(op)) {
            int state=0,index=0,previous=-1;boolean valid=true;
            for(Object x:(List)input.get("arcs")) {
                int edge=((Number)x).intValue();
                if(edge<0||edge>=e.arcs.length||previous>=0&&e.arcs[previous].to!=e.arcs[edge].from)throw new IllegalArgumentException("Discontinuous/foreign trace arc");
                int next=e.advance(state,edge);if(next<0) {valid=false;break;}state=next;previous=edge;index++;
            }
            result.put("valid",valid);result.put("first_rejected_index",valid?-1:index);result.put("via_relations",e.viaIds(state));return result;
        }
        var vehicle=(msi.gama.metamodel.agent.IAgent)input.get("vehicle");Object source=input.get("source"),target=input.get("target");
        if(source==null) {double best=Double.POSITIVE_INFINITY;for(var n:e.vertices) {double d=n.getLocation().euclidianDistanceTo(vehicle.getLocation());if(d<best) {best=d;source=n;}}}
        Integer from=e.vertexIndex.get(source),to=e.vertexIndex.get(target);if(from==null)throw new IllegalArgumentException("Routing source outside configured graph");
        int initial=state(e,vehicle,source);result.put("context_key",String.valueOf(e.key(from,initial)));
        IList<Integer> prefix=GamaListFactory.create(Types.INT);if(e.states.get(initial).incoming()>=0)prefix.add(e.states.get(initial).incoming());result.put("turn_prefix",prefix);result.put("via_relations",e.viaIds(initial));
        if("key".equals(op))return result;
        if(to==null)throw new IllegalArgumentException("Routing target outside configured graph");
        var found=e.path(scope,from,to,initial,!"query".equals(op));var path=found.path();result.put("path",path);result.put("distance",found.distance());
        if("install".equals(op)) {
            // Same public lifecycle setters as the GAMA1.9.3 primitive.
            if(path!=null)simtools.gaml.extensions.traffic.driving.DrivingSkill.setCurrentPath(vehicle,path);
            else {simtools.gaml.extensions.traffic.driving.DrivingSkill.setCurrentIndex(vehicle,-1);simtools.gaml.extensions.traffic.driving.DrivingSkill.setCurrentTarget(vehicle,null);simtools.gaml.extensions.traffic.driving.DrivingSkill.setFinalTarget(vehicle,null);simtools.gaml.extensions.traffic.driving.DrivingSkill.setCurrentPath(vehicle,null);}
        }
        return result;
    }
}
