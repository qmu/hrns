import json,unittest
from types import SimpleNamespace
from probe_claude_model_policy import object_absent
class ObjectAbsence(unittest.TestCase):
    def test_exact_plain_and_json_missing_messages_only(self):
        for kind,message in [('container','No such container: owned'),('network','network owned not found'),('volume','get owned: no such volume')]:
            forms=[('Error response from daemon: '+message).encode(),('Error response from daemon: '+json.dumps({'message':message})).encode()]
            for stderr in forms:
                row=SimpleNamespace(returncode=1,stdout=b'[]\n',stderr=stderr)
                self.assertTrue(object_absent(row,kind,'owned'))
                self.assertFalse(object_absent(row,kind,'other'))
                for code,stdout in [(0,b'[]'),(125,b'[]'),(True,b'[]'),(1,b''),(1,b'[{"Id":"exists"}]')]:
                    self.assertFalse(object_absent(SimpleNamespace(returncode=code,stdout=stdout,stderr=stderr),kind,'owned'))
            for suffix in [json.dumps({'message':message,'retry':True}),'{"message":"wrong","message":'+json.dumps(message)+'}',json.dumps({'message':[message]}),json.dumps({'message':'\ud800'}),'not JSON']:
                self.assertFalse(object_absent(SimpleNamespace(returncode=1,stdout=b'[]',stderr=('Error response from daemon: '+suffix).encode()),kind,'owned'))
            self.assertFalse(object_absent(SimpleNamespace(returncode=1,stdout=b'[]',stderr=b'cannot connect to Docker daemon'),kind,'owned'))
if __name__=='__main__':unittest.main()
