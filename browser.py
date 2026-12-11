import socket, ssl, time, json

class URL:
    connections = {}
    cache = {}

    def __init__(self, url):
        if "://" in url:
            self.scheme, url = url.split("://", 1)
            if "view-source" in self.scheme:
                self.view, self.scheme = self.scheme.split(":", 1)
            else:
                self.view = None
        else:
            self.scheme = "file"
            self.view = None
        assert self.scheme in ["http", "https", "file", "data"]

        if self.scheme == "http":
            self.port = 80
            self.content_type = "text/html"
        elif self.scheme == "https":
            self.port = 443
            self.content_type = "text/html"
        elif self.scheme == "file":
            self.content_type = "application/pdf"
        elif self.scheme == "data":
            self.content_type = "text/html"
        else:
            self.scheme = "file"
            self.content_type = "application/pdf"
        if "/" not in url:
            url = url + "/"
        self.host, url = url.split("/", 1)
        self.path = "/" + url

        if ":" in self.host and "http" in self.scheme:
            self.host, port = self.host.split(":", 1)
            self.port = int(port)

        self.user_agent = "Custom Python Browser 0.1 - WT"
    
    def connect(self):
        s = socket.socket(
            family=socket.AF_INET,
            type=socket.SOCK_STREAM,
            proto=socket.IPPROTO_TCP,
        )
        s.connect((self.host, self.port))
        if self.scheme == "https":
            ctx = ssl.create_default_context()
            s = ctx.wrap_socket(s, server_hostname=self.host)
        return s, s.makefile("rb")
    
    def load_cache(self):
        try:
            with open("cache.json", encoding="utf-8") as f:
                URL.cache = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            URL.cache = {}
    
    def cache_resource(self, resource, url, max_age):
        currTime = time.time()
        URL.cache[url] = [resource, currTime + max_age]
        self.save_cache()
        print("resource cached and saved")

    def save_cache(self):
        json_cache = json.dumps(URL.cache, indent=4)
        with open("cache.json", "w") as data:
            data.write(json_cache)
    
    def request(self):
        self.load_cache()
        view = bool(self.view)

        if self.scheme == "file":
            with open(self.path, encoding="utf-8") as file:
                return [file.read(), view]

        url_link = "{}://{}:{}{}".format(self.scheme, self.host, self.port, self.path)
        entry = URL.cache.get(url_link)
        if entry and time.time() < entry[1]:
            print("cache retrieved")
            return [entry[0], view]
            
        request = "GET {} HTTP/1.0\r\n".format(self.path)
        request += "Host: {}\r\n".format(self.host)
        request += "Connection: keep alive\r\n"
        request += "Content-Type: {}\r\n".format(self.content_type)
        request += "User-Agent: {}\r\n".format(self.user_agent)
        request += "\r\n"

        key = (self.scheme, self.host, self.port)
        while True:
            reused = key in URL.connections
            s, response = URL.connections.pop(key) if reused else self.connect()
            try:
                s.sendall(request.encode("utf8"))
                statusline = response.readline()
            except ConnectionError:
                statusline = b""
            if statusline:
                break
            response.close()
            s.close()
            if not reused:
                raise ConnectionError("server closed the connection...")

        version, status, explanation = statusline.decode("utf8").split(" ", 2)

        response_headers = {}
        while True:
            line = response.readline()
            if line in (b"\r\n",b''): break
            header, value = line.decode("utf8").split(":", 1)
            response_headers[header.casefold()] = value.strip()

        assert "transfer-encoding" not in response_headers
        assert "content-encoding" not in response_headers

        if int(status) >= 300 and int(status) < 400:
            new_url = response_headers.get("location")
            if self.host not in new_url:
                new_url = self.scheme + "://" + self.host + new_url
            load(URL(new_url))
            return

        length = response_headers.get("content-length")
        if length is not None:
            body = response.read(int(length))
        else:
            body = response.read()

        if length is not None and response_headers.get("connection", "").casefold() == "keep-alive":
            URL.connections[key] = (s, response)
        else:
            response.close()
            s.close()
        
        content = body.decode("utf8")
        directives = [
            d.strip().casefold()
            for d in response_headers.get("cache-control", "").split(",")
        ]
        if status == "200" and not {"no-store", "no-cache"} & set(directives):
            for d in directives:
                if d.startswith("max-age="):
                    self.cache_resource(content, url_link, int(d.split("=")[1]))

        return [content, view]


def show(body):
    in_tag = False
    entity = False
    entities = {
        "&lt;": "<", 
        "&gt;": ">"
    }
    if body[1]:
        print(body[0])
    else:
        temp = ""
        for c in body[0]:
            if c == "<": in_tag = True
            elif c == ">": in_tag = False
            elif not in_tag:
                if c == "&":
                    entity = True
                    temp += c
                elif c == ";":
                    temp += c
                    entity = False
                    if temp in entities: print(entities[temp], end="")
                    temp = ""
                elif entity: temp += c
                elif not entity: print(c, end="")

def load(url):
    body = url.request()
    if body:
        show(body)

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        load(URL('https://example.org/'))
    else:
        load(URL(sys.argv[1]))