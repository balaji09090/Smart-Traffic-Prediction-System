
import socket
import ssl

HOST = "ac-edjutxw-shard-00-00.pckolji.mongodb.net"
PORT = 27017

print("Python SSL version:", ssl.OPENSSL_VERSION)
print("Testing TLS connection to MongoDB Atlas...")

try:
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2

    with socket.create_connection((HOST, PORT), timeout=10) as sock:
        with context.wrap_socket(sock, server_hostname=HOST) as tls:
            print("TLS handshake successful!")
            print("TLS version:", tls.version())
            print("Certificate:", tls.getpeercert().get("subject"))

except Exception as error:
    print("TLS handshake failed!")
    print("Error:", repr(error))
