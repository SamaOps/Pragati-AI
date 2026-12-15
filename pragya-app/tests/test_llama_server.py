"""What the app asks the offline AI engine (llama-server) for, with a stand-in server."""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from pragya import paths
from pragya.llm import Helper
from pragya.safety import Safety


class LlamaServerTest(unittest.TestCase):
    def test_thinking_is_off(self):
        """Gemma 4 with thinking on spends every token on it, and the child gets no answer."""
        asked = []

        class Server(BaseHTTPRequestHandler):
            def do_POST(self):
                asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                out = json.dumps({"choices": [{"message": {"content": "A short answer."}}]}).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(out))); self.end_headers()
                self.wfile.write(out)

            def log_message(self, *a): pass

        srv = HTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        h = Helper(paths.CONTENT_DIR, paths.CONTENT_DIR, paths.CONTENT_DIR, Safety(paths.CONTENT_DIR), log=lambda m: None)
        h.port = srv.server_address[1]
        self.assertEqual(h._chat("Hello", "", "English"), "A short answer.")
        self.assertIs(asked[0]["chat_template_kwargs"]["enable_thinking"], False)


if __name__ == "__main__":
    unittest.main()
