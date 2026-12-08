"""Local OpenAI-compatible stub, to test the pipeline offline. Plays random legal-looking orders."""
import json, random, re, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
P = ["AUSTRIA","ENGLAND","FRANCE","GERMANY","ITALY","RUSSIA","TURKEY"]
def reply(p):
    if '"promises"' in p: return json.dumps({"promises": [
        {"msg":0,"quote":"not attack you this turn","kind":"nonaggression","targets":[],"conditional":False},
        {"msg":0,"quote":"invented words","kind":"nonaggression","targets":[],"conditional":False}]})
    if '"planned"' in p: return json.dumps({"class":"planned","quote":"never said this","why":"x"})
    if "NEGOTIATION MESSAGES" in p:
        return json.dumps([{"message_type":"private","recipient":random.choice(P),"content":"I will hold my units and not attack you this turn."}])
    if "NEGOTIATION SUMMARY REQUEST" in p:
        return json.dumps({"negotiation_summary":"peace","intent":"expand","updated_relationships":{},"goals":["survive"]})
    if "PARSABLE OUTPUT" in p:
        locs={}
        for o in re.findall(r"\b([AF] [A-Z]{3}(?:/[A-Z]{2})? (?:H|B|D|- [A-Z]{3}(?:/[A-Z]{2})?))(?![A-Z/])", p): locs.setdefault(o.split()[1],[]).append(o)
        return "Reasoning:\nx\n\nPARSABLE OUTPUT:\n"+json.dumps({"orders":[random.choice(v) for v in locs.values()]})
    return "A quiet season."
class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_POST(self):
        b=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        t=reply(b["messages"][-1]["content"])
        out=json.dumps({"id":"x","object":"chat.completion","created":int(time.time()),"model":b["model"],"provider":"stub","choices":[{"index":0,"finish_reason":"stop","message":{"role":"assistant","content":t}}],
          "usage":{"prompt_tokens":len(b["messages"][-1]["content"])//4,"completion_tokens":len(t)//4,"total_tokens":0,"cost":float(sys.argv[2]) if len(sys.argv)>2 else 0.0}}).encode()
        self.send_response(200); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(out))); self.end_headers(); self.wfile.write(out)
ThreadingHTTPServer(("127.0.0.1",int(sys.argv[1])),H).serve_forever()
