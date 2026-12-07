package evstation.ranrkernel;
import java.util.*;
import java.io.*;
/** Deterministic test transport only; service calculations remain in the native engine. */
public final class VinfastHarness {
 static String json(Object v){if(v instanceof Map){List<String> a=new ArrayList<>();((Map<?,?>)v).forEach((k,x)->a.add(json(String.valueOf(k))+":"+json(x)));return "{"+String.join(",",a)+"}";}if(v instanceof List){List<String>a=new ArrayList<>();for(Object x:(List<?>)v)a.add(json(x));return "["+String.join(",",a)+"]";}if(v instanceof String)return "\""+((String)v).replace("\\","\\\\").replace("\"","\\\"")+"\"";return String.valueOf(v);}
 public static void main(String[] args)throws Exception{
  Map<String,Object> config=new LinkedHashMap<>(),state=null;List<Map<String,Object>> profiles=new ArrayList<>();
  Scanner reader=new Scanner(System.in);
  while(reader.hasNextLine()){
   String[] p=reader.nextLine().split(",");
   if(p[0].equals("C"))config.put(p[1],Double.valueOf(p[2]));
   else if(p[0].equals("P"))profiles.add(VinfastInfrastructure.record("key",p[1],"name",p[2],"battery_capacity_kwh",Double.valueOf(p[3]),"consumption_kwh_km",Double.valueOf(p[4]),"max_kw",Double.valueOf(p[5]),"private_count",Integer.valueOf(p[6]),"taxi_count",Integer.valueOf(p[7])));
   else if(p[0].equals("F")){List<Object> result=new ArrayList<>();int count=Integer.parseInt(p[2]),base=p[1].equals("taxi")?20000:10000;for(int i=0;i<count;i++)result.add(VinfastInfrastructure.fleet(VinfastInfrastructure.record("config",Map.of("profiles",profiles),"category",p[1],"count",count,"seed",Double.valueOf(p[3]),"id",base+i)));System.out.println(json(result));}
   else if(p[0].equals("I"))state=VinfastInfrastructure.robot(VinfastInfrastructure.record("action","initialize","config",config));
   else if(p[0].equals("J")){Map<String,Object> j=VinfastInfrastructure.record("id",p[1],"at",Double.valueOf(p[2]),"energy",Double.valueOf(p[3]),"max_kw",Double.valueOf(p[4]),"stop",Double.valueOf(p[5]),"capacity",p.length>6?Double.valueOf(p[6]):100.0);state=VinfastInfrastructure.robot(VinfastInfrastructure.record("state",state,"jobs",List.of(j),"until",state.get("clock")));}
   else if(p[0].equals("A"))state=VinfastInfrastructure.robot(VinfastInfrastructure.record("state",state,"until",Double.valueOf(p[1])));
   else if(p[0].equals("T")){VinfastInfrastructure.Engine engine=new VinfastInfrastructure.Engine(state);double begin=engine.clock,dt=Double.parseDouble(p[2]);for(int i=1;i<=Integer.parseInt(p[1]);i++)engine.advance(begin+i*dt);}
   else if(p[0].equals("U")){java.security.MessageDigest md=java.security.MessageDigest.getInstance("SHA-256");double begin=((Number)state.get("clock")).doubleValue(),dt=Double.parseDouble(p[2]);for(int i=1;i<=Integer.parseInt(p[1]);i++){state=VinfastInfrastructure.robot(VinfastInfrastructure.record("state",state,"until",begin+i*dt));md.update(json(state.get("events")).getBytes(java.nio.charset.StandardCharsets.UTF_8));}System.out.println(json(VinfastInfrastructure.record("event_stream_sha256",java.util.HexFormat.of().formatHex(md.digest()),"steps",Integer.parseInt(p[1]))));}
   else if(p[0].equals("E"))System.out.println(json(VinfastInfrastructure.robot(VinfastInfrastructure.record("action","export_telemetry","state",state))));
   else if(p[0].equals("O"))state=VinfastInfrastructure.robot(VinfastInfrastructure.record("state",state,"service_factor",Double.valueOf(p[1]),"grid_factor",Double.valueOf(p[2]),"until",state.get("clock")));
   else if(p[0].equals("S"))System.out.println(json(state));
   else if(p[0].equals("B"))System.out.println(json(VinfastInfrastructure.robot(VinfastInfrastructure.record("action","shadow","state",state,"jobs",List.of()))));
   else if(p[0].equals("H"))System.out.println(json(VinfastInfrastructure.robot(VinfastInfrastructure.record("action","shadow","state",state,"jobs",List.of(VinfastInfrastructure.record("at",Double.valueOf(p[1]),"energy",Double.valueOf(p[2]),"max_kw",Double.valueOf(p[3])))))));
  }
 }
}
