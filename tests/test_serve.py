"""The public server hands out web/ and nothing else."""

import http.client
import threading
import unittest
from http.server import ThreadingHTTPServer

from harbinger import WEB_DIR
from harbinger.serve import HOST, Handler


class Paths(unittest.TestCase):
    def test_no_path_reaches_the_disk_outside_web(self):
        r"""resolve() on \\host\share makes Windows connect to it, so such a path is refused before it (2026-12-22 review)."""
        srv = ThreadingHTTPServer((HOST, 0), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

        def status(path):
            c = http.client.HTTPConnection(HOST, srv.server_port, timeout=10)
            c.putrequest("GET", path, skip_host=True)
            c.endheaders()
            return c.getresponse().status

        self.assertEqual(status("/library"), 200)
        for bad in (r"/x\..\index.html", r"/\\127.0.0.1\share\x.html", f"/{WEB_DIR.as_posix()}/index.html",
                    f"//{WEB_DIR.as_posix()}/index.html", "/../AGENTS.md"):
            self.assertEqual(status(bad), 404, bad)


if __name__ == "__main__":
    unittest.main()
