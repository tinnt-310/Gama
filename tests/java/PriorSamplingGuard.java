import java.util.*;
import evstation.ranrkernel.RanrKernel;
public class PriorSamplingGuard {
 public static void main(String[] args) {
  int cases=0;boolean differentSeeds=false,differentBlocks=false;
  for(int size:new int[]{1,2,3,11,128})for(int entity:new int[]{0,2,701,704})for(int block:new int[]{0,1,3,511}) {
   int[] first=RanrKernel.stratifiedPriorPermutation(900001,entity,block,size);
   int[] again=RanrKernel.stratifiedPriorPermutation(900001,entity,block,size);
   if(!Arrays.equals(first,again))throw new AssertionError("Nonreproducible block");
   boolean[] seen=new boolean[size];for(int i:first){if(i<0 || i>=size || seen[i])throw new AssertionError("Not a permutation");seen[i]=true;}
   differentSeeds|=!Arrays.equals(first,RanrKernel.stratifiedPriorPermutation(900002,entity,block,size));
   differentBlocks|=!Arrays.equals(first,RanrKernel.stratifiedPriorPermutation(900001,entity,block+1,size));
   int[] counts=new int[size];for(int draw=0;draw<size*3+size/2;draw++) {
    int[] permutation=RanrKernel.stratifiedPriorPermutation(900001,entity,draw/size,size);counts[permutation[draw%size]]++;
   }
   for(int count:counts)if(count<3 || count>4)throw new AssertionError("Unbalanced partial block");
   cases++;
  }
  if(!differentSeeds || !differentBlocks)throw new AssertionError("Seed/block keys ignored");
  try{RanrKernel.stratifiedPriorPermutation(1,1,0,0);throw new AssertionError("Invalid size accepted");}catch(IllegalArgumentException expected){}
  System.out.println("PRIOR_SAMPLING_GUARD_PASS cases="+cases+" seed_and_block_keys_verified=true");
 }
}
