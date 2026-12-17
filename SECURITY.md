# Security boundaries and pilot gates

This repository contains a local research prototype, not production-grade security. Keep the service loopback-only. HMAC token authentication and scope-prefix checks are research mechanisms, not production tenant identity. Do not commit actual tokens, private keys, customer data or credentials. Use synthetic or explicitly consented workloads only.

Before a pilot: threat model; mTLS/TLS; credential rotation; explicit deny-by-default authorization; least privilege and isolation; protocol rate/size limits; replay handling; durable audit export; observability; dependency and independent security review. No production deployment is approved by this document.
