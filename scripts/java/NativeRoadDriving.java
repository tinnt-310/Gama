/*
 * Road/path lifecycle adapted from GAMA1.9.3 DrivingSkill.java.
 * (c)2007-2023 UMI209 UMMISCO IRD/SU & Partners (IRIT,MIAT,TLU,CTU).
 * GAMA is GPLv3; see GAMA_TRAFFIC_LICENSE.txt and GAMA_TRAFFIC_SOURCE.md.
 * Local correction: road admission tests forward displacement over the actual
 * remaining integration interval, never end-speed over the entire world tick.
 */
package evstation.ranrkernel;

import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.util.Map;
import msi.gama.metamodel.agent.IAgent;
import msi.gama.runtime.IScope;
import msi.gama.runtime.concurrent.GamaExecutorService;
import msi.gama.runtime.exceptions.GamaRuntimeException;
import msi.gama.util.path.IPath;
import msi.gaml.descriptions.ConstantExpressionDescription;
import msi.gaml.operators.Random;
import msi.gaml.statements.Arguments;
import simtools.gaml.extensions.traffic.driving.DrivingSkill;
import simtools.gaml.extensions.traffic.driving.RoadSkill;

/** Native GAMA road traversal with a time-consistent admission condition. */
public class NativeRoadDriving extends DrivingSkill {
    private final double explicitInterval;
    private final double physicalBegin;
    public NativeRoadDriving() { explicitInterval=Double.NaN; physicalBegin=Double.NaN; }
    public NativeRoadDriving(double seconds,double begin) {
        if(!Double.isFinite(seconds)||seconds<0.0||!Double.isFinite(begin)||begin<0.0)
            throw new IllegalArgumentException("Finite positive driving interval required");
        explicitInterval=seconds; physicalBegin=begin;
    }

    // The public native MOBIL API resides in a non-exported OSGi package. Resolve
    // it through its own registered bundle loader; no class/runtime is patched.
    private static final Method CHOOSE_LANE;
    static {
        try {
            Class<?> mobil=DrivingSkill.class.getClassLoader().loadClass(
                "simtools.gaml.extensions.traffic.driving.carfollowing.MOBIL");
            CHOOSE_LANE=mobil.getMethod("chooseLane",IScope.class,IAgent.class,IAgent.class,int.class);
        } catch(ReflectiveOperationException error) { throw new ExceptionInInitializerError(error); }
    }
    private static Map.Entry<?,?> chooseLane(IScope scope,IAgent vehicle,IAgent road,int lane) {
        try {
            // Native ImmutablePair implements the standard Java Map.Entry API.
            return (Map.Entry<?,?>)CHOOSE_LANE.invoke(null,scope,vehicle,road,lane);
        } catch(IllegalAccessException error) {
            throw new IllegalStateException("Cannot invoke registered native MOBIL",error);
        } catch(InvocationTargetException error) {
            Throwable cause=error.getCause();
            if(cause instanceof RuntimeException runtime) throw runtime;
            if(cause instanceof Error fatal) throw fatal;
            throw new IllegalStateException("Native MOBIL failed",cause);
        }
    }
    private static boolean canAdvance(double speed,double acceleration,double seconds) {
        if(acceleration==-Double.MAX_VALUE) return false; // Native overlap sentinel.
        if(!Double.isFinite(speed)||!Double.isFinite(acceleration)||!Double.isFinite(seconds))
            throw new IllegalArgumentException("Nonfinite native road-entry kinematics");
        double interval=Math.min(1.0,seconds);
        if(interval<=0.0) return false;
        double stoppingTime=acceleration<0.0 ? speed/(-acceleration) : interval;
        double elapsed=Math.min(interval,stoppingTime);
        return speed*elapsed+0.5*acceleration*elapsed*elapsed>0.0;
    }
    @Override public boolean primDrive(IScope scope) {
        if(Double.isNaN(explicitInterval)) return driveInterval(scope);
        NativeMobil.observeClock(scope.getAgent(),physicalBegin);
        try { return explicitInterval==0.0 ? true : driveInterval(scope); }
        finally { NativeMobil.observeClock(scope.getAgent(),physicalBegin+explicitInterval); }
    }
    private Map.Entry<?,?> physicalChoice(IScope scope,IAgent v,IAgent road,int lane,double remaining) {
        return Double.isNaN(explicitInterval) ? chooseLane(scope,v,road,lane)
            : NativeMobil.chooseLane(scope,v,road,lane,physicalBegin+explicitInterval-remaining,remaining);
    }
    /** Finalize at the funded interval boundary, without another motion/RNG call.
     * Exact native geometry is used; no coordinate or timestamp rounding.
     */
    private boolean finishEndpoint(IScope scope,IAgent vehicle) {
        IPath path=getCurrentPath(vehicle);
        IAgent finish=getFinalTarget(vehicle);
        Object location=vehicle.getLocation();
        if(path!=null && finish!=null
                && getCurrentIndex(vehicle)==path.getEdgeList().size()-1
                && location.equals(finish.getLocation())) {
            MotorcarRouting.completed(scope,vehicle);
            setCurrentIndex(vehicle,-1);setCurrentTarget(vehicle,null);
            setFinalTarget(vehicle,null);setCurrentPath(vehicle,null);
            return true;
        }
        return false;
    }
    private boolean driveInterval(IScope scope) {
        if(GamaExecutorService.CONCURRENCY_SPECIES.getValue())
            throw GamaRuntimeException.error("Driving agents cannot be scheduled in parallel.",scope);
        IAgent vehicle=scope.getAgent();
        IPath path=getCurrentPath(vehicle);
        if(path==null) throw GamaRuntimeException.warning(
            vehicle.getName()+" has no valid native driving path",scope);
        if(finishEndpoint(scope,vehicle)) return true;
        if(getCurrentIndex(vehicle)==-1) setNextRoad(vehicle,(IAgent)path.getEdgeList().get(0));
        var context=vehicle.getSpecies();
        var impact=context.getAction("external_factor_impact");
        Arguments impactArguments=new Arguments();
        double remaining=scope.getSimulation().getClock().getStepInSeconds();
        if(!Double.isNaN(explicitInterval)) {
            if(explicitInterval>remaining+1e-12)
                throw new IllegalArgumentException("Physical interval exceeds the registered world tick");
            remaining=explicitInterval;
        }
        int transitions=0;
        while(remaining>0.0) {
            transitions++;
            Object location=vehicle.getLocation();
            IAgent target=getCurrentTarget(vehicle);
            if(finishEndpoint(scope,vehicle)) return true;
            Map.Entry<?,?> choice;
            if(location.equals(target.getLocation())) {
                IAgent road=getNextRoad(vehicle);
                if(road==null) {
                    if(transitions>1) return true;
                    throw GamaRuntimeException.warning(vehicle.getName()+" stopped at the end of its native path",scope);
                }
                boolean reverse=!location.equals(RoadSkill.getSourceNode(road).getLocation());
                if(!readyToCross(scope,vehicle,target,road)) { setSpeed(vehicle,0.0);return true; }
                var choose=context.getAction("choose_lane");
                Arguments laneArguments=new Arguments();
                laneArguments.put("new_road",ConstantExpressionDescription.create(road));
                choose.setRuntimeArgs(scope,laneArguments);
                int requested=(Integer)choose.executeOn(scope);
                choice=physicalChoice(scope,vehicle,road,requested,remaining);
                if(choice==null) return false;
                double acceleration=((Number)choice.getValue()).doubleValue();
                if(!canAdvance(getSpeed(vehicle),acceleration,remaining)) {
                    setSpeed(vehicle,0.0);
                    boolean block=Random.opFlip(scope,getProbaBlockNode(vehicle));
                    IAgent old=getCurrentRoad(vehicle);
                    if(old!=null&&block) blockIntersection(scope,old,road,target);
                    return true;
                }
                context.getAction("on_entering_new_road").executeOn(scope);
                impactArguments.put("remaining_time",ConstantExpressionDescription.create(remaining));
                impactArguments.put("new_road",ConstantExpressionDescription.create(road));
                impact.setRuntimeArgs(scope,impactArguments);
                remaining=(Double)impact.executeOn(scope);
                if(remaining<=0.0) return false;
                int index=getCurrentIndex(vehicle)+1;
                IAgent nextTarget=getTargets(vehicle).get(index+1);
                IPath currentPath=getCurrentPath(vehicle);
                IAgent following=index<currentPath.getEdgeList().size()-1
                    ? (IAgent)currentPath.getEdgeList().get(index+1) : null;
                setCurrentIndex(vehicle,index);setNextRoad(vehicle,following);
                setCurrentTarget(vehicle,nextTarget);setViolatingOneway(vehicle,reverse);
                unregister(scope,vehicle);
                RoadSkill.register(scope,vehicle,road,((Number)choice.getKey()).intValue());
            } else {
                choice=physicalChoice(scope,vehicle,getCurrentRoad(vehicle),getLowestLane(vehicle),remaining);
                if(choice==null) return false;
            }
            IAgent occupiedRoad=getCurrentRoad(vehicle);
            int occupiedLane=getLowestLane(vehicle);
            double physicalAt=physicalBegin+explicitInterval-remaining;
            remaining=moveAcrossSegments(scope,((Number)choice.getValue()).doubleValue(),
                remaining,((Number)choice.getKey()).intValue());
            if(!Double.isNaN(explicitInterval) && getCurrentRoad(vehicle)==occupiedRoad
                    && getLowestLane(vehicle)!=occupiedLane)
                NativeMobil.changedLane(vehicle,physicalAt);
            MotorcarRouting.completed(scope,vehicle);
            if(finishEndpoint(scope,vehicle)) return true;
        }
        return true;
    }
}
