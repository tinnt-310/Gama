package gaml.additions.ranrkernel;

import msi.gaml.compilation.AbstractGamlAdditions;
import msi.gama.util.IMap;

/** Same registration signature emitted by the installed GAMA1.9.3 processor. */
public class RanrGamlAdditions extends AbstractGamlAdditions {
    @Override public void initialize() throws SecurityException, NoSuchMethodException {
        System.out.println("RANR_KERNEL_ABI=utf8-counter-v1 " +
            evstation.ranrkernel.RanrKernel.class.getProtectionDomain().getCodeSource().getLocation());
        _operator(S("ranr_kernel_route"), evstation.ranrkernel.RanrKernel.class.getMethod("route",SC,GM),
                  null,AI,GM,F,10,0,4,-13,
                  (scope,args)->evstation.ranrkernel.RanrKernel.route(scope,(IMap)args[0]),F);
        _operator(S("ranr_kernel_utf8_bytes"), evstation.ranrkernel.RanrKernel.class.getMethod("utf8Bytes",SC,GM),
                  null,AI,Integer.class,F,1,0,0,-13,
                  (scope,args)->evstation.ranrkernel.RanrKernel.utf8Bytes(scope,(IMap)args[0]),F);
        _operator(S("ranr_kernel_fleet"), evstation.ranrkernel.RanrKernel.class.getMethod("fleet",SC,GM),
                  null,AI,GM,F,10,0,4,-13,
                  (scope,args)->evstation.ranrkernel.RanrKernel.fleet(scope,(IMap)args[0]),F);
        _operator(S("ranr_kernel_robot"), evstation.ranrkernel.RanrKernel.class.getMethod("robot",SC,GM),
                  null,AI,GM,F,10,0,4,-13,
                  (scope,args)->evstation.ranrkernel.RanrKernel.robot(scope,(IMap)args[0]),F);
        _operator(S("ranr_kernel_drive"), evstation.ranrkernel.RanrKernel.class.getMethod("drive",SC,msi.gama.metamodel.agent.IAgent.class),
                  null,AI,Boolean.class,F,3,0,0,-13,
                  (scope,args)->evstation.ranrkernel.RanrKernel.drive(scope,(msi.gama.metamodel.agent.IAgent)args[0]),F);

        _operator(S("ranr_kernel_drive_for"), evstation.ranrkernel.RanrKernel.class.getMethod("driveFor",SC,GM),
                  null,AI,Boolean.class,F,3,0,0,-13,
                  (scope,args)->evstation.ranrkernel.RanrKernel.driveFor(scope,(IMap)args[0]),F);

        _operator(S("ranr_kernel_clock_state"), evstation.ranrkernel.RanrKernel.class.getMethod("clockState",SC,msi.gama.metamodel.agent.IAgent.class),
                  null,AI,GM,F,10,0,4,-13,
                  (scope,args)->evstation.ranrkernel.RanrKernel.clockState(scope,(msi.gama.metamodel.agent.IAgent)args[0]),F);
        _operator(S("ranr_kernel_schedule"), evstation.ranrkernel.RanrKernel.class.getMethod("schedule",SC,GM),
                  null,AI,GM,F,10,0,4,-13,
                  (scope,args)->evstation.ranrkernel.RanrKernel.schedule(scope,(IMap)args[0]),F);
        _operator(S("ranr_kernel_future"), evstation.ranrkernel.RanrKernel.class.getMethod("future",SC,GM),
                  null,AI,LI,F,5,10,0,-13,
                  (scope,args)->evstation.ranrkernel.RanrKernel.future(scope,(IMap)args[0]),F);
        _operator(S("ranr_kernel_estimate"), evstation.ranrkernel.RanrKernel.class.getMethod("estimate",SC,GM),
                  null,AI,GM,F,10,0,4,-13,
                  (scope,args)->evstation.ranrkernel.RanrKernel.estimate(scope,(IMap)args[0]),F);
        _operator(S("ranr_kernel_external_decide"), evstation.ranrkernel.RanrKernel.class.getMethod("externalDecide",SC,GM),
                  null,AI,GM,F,10,0,4,-13,
                  (scope,args)->evstation.ranrkernel.RanrKernel.externalDecide(scope,(IMap)args[0]),F);
    }
}
