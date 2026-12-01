package evstation.ranrkernel;
import java.util.*;
import java.lang.reflect.*;
import java.io.*;
public final class ExactQueueHarness {
 public static void main(String[] args)throws Exception {
  Scanner in=new Scanner(System.in);String[] header=in.nextLine().split(",");
  double[] powers=Arrays.stream(in.nextLine().split(",")).mapToDouble(Double::parseDouble).toArray();
  List<Map<String,Object>> jobs=new ArrayList<>();
  while(in.hasNextLine()) {String line=in.nextLine();if(line.isBlank())continue;String[] v=line.split(",");
   Map<String,Object> job=new LinkedHashMap<>();job.put("at",Double.parseDouble(v[0]));job.put("energy",Double.parseDouble(v[1]));job.put("max_kw",Double.parseDouble(v[2]));
   if(!v[3].equals("-"))job.put("port",Integer.parseInt(v[3]));
   if(v.length>4)job.put("service_until",Double.parseDouble(v[4]));jobs.add(job);
  }
  Method m=RanrKernel.class.getDeclaredMethod("exactConstantQueue",double.class,double[].class,List.class,double.class,double.class,double[].class);m.setAccessible(true);
  double[] factors=Arrays.stream(header[3].split(":" )).mapToDouble(Double::parseDouble).toArray();
  Object result;
  try {result=m.invoke(null,Double.parseDouble(header[0]),powers,jobs,Double.parseDouble(header[1]),Double.parseDouble(header[2]),factors);}
  catch(InvocationTargetException error){throw new IllegalArgumentException(error.getCause());}
  List<String> fields=new ArrayList<>();
  for(String name:List.of("starts","finishes","services","waits","remaining","received")) {
   Field f=result.getClass().getDeclaredField(name);f.setAccessible(true);fields.add("\""+name+"\":"+Arrays.toString((double[])f.get(result)));
  }
  Field f=result.getClass().getDeclaredField("cleared");f.setAccessible(true);fields.add("\"cleared\":"+f.get(result));
  System.out.println("{"+String.join(",",fields)+"}");
 }
}
