"""Extract actual production queue methods, retaining untouched scheduler oracle.

No GAMA boot, no synthetic fitness, no edit of frozen source or sealed artifacts.
"""
from pathlib import Path
import hashlib,json
D=Path(__file__).resolve().parents[4];source=D/'source/scripts/java/RanrKernel.java'
s=source.read_text()
start=s.index('    private static final class ReadyQueue {')
end=s.index('    private static Shadow[] shadowPair(',start)
classes=s[start:end]
start=s.index('    private static Schedule scheduleRaw(double tick')
legacy=s[start:s.rfind('\n}')]
header='''import java.util.*;
public final class IncrementalDesVerification {
 private static double get(Map<?,?> row,String key,double fallback){Object v=row.get(key);return v==null?fallback:((Number)v).doubleValue();}
'''
tests=(Path(__file__).parent/'verifier_body.java.txt').read_text()
p=D/'engineering/IncrementalDesVerification.java';p.parent.mkdir(exist_ok=True)
qstart=s.index('    private static double quantile(');qend=s.index('    /** Per-estimate',qstart)
p.write_text(header+s[qstart:qend]+classes+'\n'+legacy+'\n'+tests+'\n}\n')
(D/'engineering/EXTRACTION.json').write_text(json.dumps(dict(source=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),generated=str(p),generated_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),oracle='Untouched production scheduleRaw; complete State and pairedSchedule method bodies extracted verbatim',full_GAMA=False),indent=2)+'\n')
print(p)
