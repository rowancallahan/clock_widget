"""Take the preview pictures out of a job log: python log_pics.py LOG OUTDIR"""
import base64, os, re, sys
s = open(sys.argv[1]).read(); os.makedirs(sys.argv[2], exist_ok=True); m = re.findall(r"^PIC (\w+) BEGIN\n([A-Za-z0-9+/=\n]+?)\nPIC \1 END$", s, re.M); assert m, "no pictures in the log yet"
for n, b in m: open(os.path.join(sys.argv[2], n + ".jpg"), "wb").write(base64.b64decode(b.replace("\n", ""), validate=True)); print(n)
