/*******************************************************************************************************
 *
 * MOBIL.java, in simtools.gaml.extensions.traffic, is part of the source code of the GAMA modeling and simulation
 * platform (v.1.9.3).
 *
 * (c) 2007-2023 UMI 209 UMMISCO IRD/SU & Partners (IRIT, MIAT, TLU, CTU)
 *
 * Visit https://github.com/gama-platform/gama for license information and contacts.
 *
 ********************************************************************************************************/
package evstation.ranrkernel;

import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getAccBias;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getAccGainThreshold;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getAllowedLanes;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getLCCooldown;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getLaneChangeLimit;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getLeadingDistance;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getMaxSafeDeceleration;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getNumLanesOccupied;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getPolitenessFactor;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getProbaUseLinkedRoad;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getRightSideDriving;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getSpeed;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getTimeSinceLC;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.getVehicleLength;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.setFollower;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.setLeadingDistance;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.setLeadingSpeed;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.setLeadingVehicle;
import static simtools.gaml.extensions.traffic.driving.DrivingSkill.setTimeSinceLC;




import java.util.List;
import java.util.stream.IntStream;




import msi.gama.metamodel.agent.IAgent;
import msi.gama.runtime.IScope;
import msi.gama.runtime.exceptions.GamaRuntimeException;
import simtools.gaml.extensions.traffic.driving.RoadSkill;

/**
 * The Class MOBIL.
 */
public final class NativeMobil {
    // Native GAMA1.9.3 algorithm below; only its clock is explicit. Original
    // helper algorithms still execute in the installed registered traffic bundle.
    public static final String LAST_CHANGE="ranr_last_lane_change_physical_seconds";
    public static final String LAST_CLOCK="ranr_lane_clock_observed_seconds";
    public static final String CHANGES="ranr_physical_lane_changes";
    private static final java.lang.reflect.Method LEADER,FOLLOWER,LINKED,PROBA,ACCEL,LEFT,MIDDLE,RIGHT;
    static {
        try {
            ClassLoader loader=simtools.gaml.extensions.traffic.driving.DrivingSkill.class.getClassLoader();
            Class<?> utils=loader.loadClass("simtools.gaml.extensions.traffic.driving.carfollowing.Utils");
            Class<?> idm=loader.loadClass("simtools.gaml.extensions.traffic.driving.carfollowing.IDM");
            LEADER=utils.getMethod("findLeader",IScope.class,IAgent.class,int.class);
            Class<?> triple=LEADER.getReturnType();
            LEFT=triple.getMethod("getLeft"); MIDDLE=triple.getMethod("getMiddle"); RIGHT=triple.getMethod("getRight");
            FOLLOWER=utils.getMethod("findFollower",IScope.class,IAgent.class,int.class);
            LINKED=utils.getMethod("computeLinkedLaneLimit",IAgent.class,IAgent.class);
            PROBA=utils.getMethod("rescaleProba",double.class,double.class);
            ACCEL=idm.getMethod("computeAcceleration",IScope.class,IAgent.class,IAgent.class,double.class,double.class);
        } catch(ReflectiveOperationException error) { throw new ExceptionInInitializerError(error); }
    }
    private static Object invoke(java.lang.reflect.Method method,Object... args) {
        try { return method.invoke(null,args); }
        catch(java.lang.reflect.InvocationTargetException error) {
            if(error.getCause() instanceof RuntimeException cause) throw cause;
            throw new IllegalStateException("Native traffic helper failed",error.getCause());
        } catch(ReflectiveOperationException error) { throw new IllegalStateException(error); }
    }
    private record NativeTriple(IAgent left,Double middle,Boolean right) {
        IAgent getLeft(){return left;} Double getMiddle(){return middle;} Boolean getRight(){return right;}
    }
    private static NativeTriple nativeTriple(Object value) {
        if(value==null)return null;
        try {return new NativeTriple((IAgent)LEFT.invoke(value),(Double)MIDDLE.invoke(value),(Boolean)RIGHT.invoke(value));}
        catch(ReflectiveOperationException error){throw new IllegalStateException(error);}
    }
    private static NativeTriple findLeader(IScope scope,IAgent v,int lane) {
        return nativeTriple(invoke(LEADER,scope,v,lane));
    }
    private static NativeTriple findFollower(IScope scope,IAgent v,int lane) {
        return nativeTriple(invoke(FOLLOWER,scope,v,lane));
    }
    private static double rescaleProba(double value,double seconds) { return (Double)invoke(PROBA,value,seconds); }
    private static int computeLinkedLaneLimit(IAgent v,IAgent road) { return (Integer)invoke(LINKED,v,road); }
    private static double computeAcceleration(IScope scope,IAgent v,IAgent road,double gap,double speed) {
        return (Double)invoke(ACCEL,scope,v,road,gap,speed);
    }
    public static void observeClock(IAgent vehicle,double physicalSeconds) {
        if(!Double.isFinite(physicalSeconds)||physicalSeconds<0.0) throw new IllegalArgumentException("Invalid physical timestamp");
        Object previous=vehicle.getAttribute(LAST_CLOCK);
        if(previous instanceof Number p && physicalSeconds<p.doubleValue()-1e-9)
            throw new IllegalArgumentException("Physical lane clock reversed");
        Object stored=vehicle.getAttribute(LAST_CHANGE);
        double last=previous instanceof Number p && p.doubleValue()>=0.0 && stored instanceof Number n ? n.doubleValue() : physicalSeconds-getTimeSinceLC(vehicle);
        if(!Double.isFinite(last)||last>physicalSeconds+1e-9) throw new IllegalArgumentException("Invalid last lane-change timestamp");
        vehicle.setAttribute(LAST_CHANGE,last);
        vehicle.setAttribute(LAST_CLOCK,physicalSeconds);
        setTimeSinceLC(vehicle,Math.max(0.0,physicalSeconds-last));
    }
    static void changedLane(IAgent vehicle,double physicalSeconds) {
        vehicle.setAttribute(LAST_CHANGE,physicalSeconds);
        Object count=vehicle.getAttribute(CHANGES);
        vehicle.setAttribute(CHANGES,count instanceof Number n ? n.intValue()+1 : 1);
        setTimeSinceLC(vehicle,0.0);
    }
	/**
	 * Choose a new lane according to the lane change model MOBIL (https://traffic-simulation.de/info/info_MOBIL.html).
	 *
	 * @param scope
	 * @param road
	 *            the road which the vehicle is moving on
	 * @param segment
	 *            the index of the current road segment
	 * @param distToSegmentEnd
	 *            the distance to the endpoint of the segment
	 * @return a pair composed of the optimal lowest lane index and the resulting acceleration of the vehicle
	 */
	public static java.util.Map.Entry<Integer,Double> chooseLane(final IScope scope, final IAgent vehicle, final IAgent road,
			final int currentLowestLane, final double physicalSeconds, final double intervalSeconds) {
        observeClock(vehicle,physicalSeconds);
		double VL = getVehicleLength(vehicle);
		int numLanesOccupied = getNumLanesOccupied(vehicle);

		// Rescale probabilities based on step duration
		double timeStep = intervalSeconds;
		Double probaUseLinkedRoad = rescaleProba(getProbaUseLinkedRoad(vehicle), timeStep);

		int numCurrentLanes = RoadSkill.getNumLanes(road);
		int linkedLaneLimit = computeLinkedLaneLimit(vehicle, road);
		List<Integer> allowedLanes = getAllowedLanes(vehicle);

		int numValidRoadLanes = numCurrentLanes + linkedLaneLimit;
		if (numLanesOccupied > numValidRoadLanes) {
			String msg = String.format(
					"%s occupies %d lanes, and it is unable to enter %s where there are only %d lane(s) available",
					vehicle.getName(), numLanesOccupied, road.getName(), numValidRoadLanes);
			throw GamaRuntimeException.error(msg, scope);
		}

		// Determine the lanes which is considered for switching
		int laneChangeLimit = getLaneChangeLimit(vehicle);
		int lower = 0;
		int upper = numCurrentLanes + linkedLaneLimit - numLanesOccupied;
		if (laneChangeLimit != -1) {
			lower = Math.max(lower, currentLowestLane - laneChangeLimit);
			upper = Math.min(upper, currentLowestLane + laneChangeLimit);
		}
		List<Integer> limitedLaneRange = IntStream.rangeClosed(lower, upper).boxed().toList();

		// Compute acceleration if the vehicle stays on the same lane
		NativeTriple leaderTriple = findLeader(scope, vehicle, currentLowestLane);
		NativeTriple followerTriple = findFollower(scope, vehicle, currentLowestLane);
		IAgent currentBackVehicle = followerTriple != null ? followerTriple.getLeft() : null;
		double stayAccelM;
		if (leaderTriple.getMiddle() < 0) { // || followerTriple == null) {
			stayAccelM = -Double.MAX_VALUE;
		} else {
			// Find the leading vehicle on current lanes
			IAgent leadingVehicle = leaderTriple.getLeft();
			double leadingDist = leaderTriple.getMiddle();
			boolean leadingSameDirection = leaderTriple.getRight();
			double leadingSpeed = getSpeed(leadingVehicle);
			leadingSpeed = leadingSameDirection ? leadingSpeed : -leadingSpeed;
			setLeadingVehicle(vehicle, leadingVehicle);
			setLeadingDistance(vehicle, leadingDist);
			setLeadingSpeed(vehicle, leadingSpeed);
			setFollower(vehicle, currentBackVehicle);
			// Calculate acc(M) - Acceleration of current vehicle M if no lane change occurs
			stayAccelM = computeAcceleration(scope, vehicle, road, leadingDist, leadingSpeed);
			// Do not allow changing lane when approaching intersections
			// Reason: in some cases the vehicle is forced to slow down (e.g. approaching final target in path),
			// but it can gain acceleration by switching lanes to follow another moving vehicle.
			if (leadingVehicle != null && leadingVehicle.getSpecies().implementsSkill("intersection")
					|| getTimeSinceLC(vehicle) < getLCCooldown(vehicle)) {
                // No increment per call. Caller records actual physical time.
                observeClock(vehicle,physicalSeconds);
				return new java.util.AbstractMap.SimpleImmutableEntry<>(currentLowestLane,stayAccelM);
			}
		}
		int bestLowestLane = currentLowestLane;
		double bestAccel = stayAccelM;
		double bestIncentive = 0;

		// Examine all lanes within range
		for (int tmpLowestLane : limitedLaneRange) {
			if (tmpLowestLane == currentLowestLane
					|| !allowedLanes.isEmpty() && !allowedLanes.contains(tmpLowestLane)) {
				continue;
			}

			if ((currentLowestLane <= numCurrentLanes - numLanesOccupied
					&& tmpLowestLane > numCurrentLanes - numLanesOccupied)
					&& (scope.getRandom().next() > probaUseLinkedRoad)) {
				continue;
			}

			NativeTriple newLeaderTriple = findLeader(scope, vehicle, tmpLowestLane);
			NativeTriple newFollowerTriple = findFollower(scope, vehicle, tmpLowestLane);

			if (newLeaderTriple.getMiddle() < 0 || newFollowerTriple.getMiddle() < 0) {
				// Will crash into another vehicle if switch to this lane
				continue;
			}

			// Find the leading vehicle of M on this new lane
			IAgent leadingVehicle = newLeaderTriple.getLeft();
			double leadingDist = newLeaderTriple.getMiddle();
			boolean leadingSameDirection = newLeaderTriple.getRight();
			double leadingSpeed = getSpeed(leadingVehicle);
			leadingSpeed = leadingSameDirection ? leadingSpeed : -leadingSpeed;

			// Calculate acc'(M) - acceleration of M on new lane
			double changeAccelM = computeAcceleration(scope, vehicle, road, leadingDist, leadingSpeed);

			// Find back vehicle B' on new lane
			double stayAccelB;
			double changeAccelB;
			// Ignore follower in incentive criterion if:
			// 1. No follower was found
			// 2. New follower if switch lanes is still the old one
			// 3. The follower is actually following another vehicle
			if (newFollowerTriple.getLeft() == null || newFollowerTriple.getLeft() == currentBackVehicle
					|| getLeadingDistance(newFollowerTriple.getLeft()) < newFollowerTriple.getMiddle()) {
				stayAccelB = 0;
				changeAccelB = 0;
			} else {
				IAgent backVehicle = newFollowerTriple.getLeft();
				double backDist = newFollowerTriple.getMiddle();
				// Calculate acc(B') - acceleration of B' if M does not change to this lane
				// NOTE: in this case, the leading vehicle is the one we have found above for M
				stayAccelB =
						computeAcceleration(scope, backVehicle, road, backDist + VL + leadingDist, leadingSpeed);
				// Calculate acc'(B') - acceleration of B' if M changes to this lane
				// NOTE: in this case, M is the new leading vehicle of B'
				changeAccelB = computeAcceleration(scope, backVehicle, road, backDist, getSpeed(vehicle));
			}

			// MOBIL params
			double p = getPolitenessFactor(vehicle);
			double bSave = getMaxSafeDeceleration(vehicle);
			double aThr = getAccGainThreshold(vehicle);
			double aBias = getAccBias(vehicle);

			// Safety criterion
			if (changeAccelB <= -bSave) { continue; }

			// Incentive criterion
			boolean biasCond = getRightSideDriving(vehicle) ? tmpLowestLane < currentLowestLane
					: tmpLowestLane > currentLowestLane;
			int biasSign = biasCond ? 1 : -1;
			double incentive = changeAccelM - stayAccelM + p * (changeAccelB - stayAccelB) + aBias * biasSign;
			if (incentive > aThr && incentive > bestIncentive) {
				bestIncentive = incentive;
				bestLowestLane = tmpLowestLane;
				bestAccel = changeAccelM;
				setLeadingVehicle(vehicle, leadingVehicle);
				setLeadingDistance(vehicle, leadingDist);
				setLeadingSpeed(vehicle, leadingSpeed);
				setFollower(vehicle, newFollowerTriple.getLeft());
			}
		}

        // Selection is a proposal. Native road admission may reject it, and
        // choosing an entry lane is not a lateral change on an occupied road.
        // The driving caller records the timestamp only after the native lane
        // registry has actually changed on the same road.
        observeClock(vehicle,physicalSeconds);
		return new java.util.AbstractMap.SimpleImmutableEntry<>(bestLowestLane,bestAccel);
	}
}
