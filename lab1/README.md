# Lab 1 – Nginx and Flask

Original Nginx commands in the [main notes](../README.md#1-containers-m1).

Flask source/Dockerfiles reconstructed from the M1 notes on 9 Dec (not the recovered original files). Python base and Flask version chosen from the later lab; both use PyPI. The historical 39/0 CVE results belong to the original M1 run, not this reconstruction.

```bash
docker build -f Dockerfile.standard -t se-lab:standard .
docker run -d --rm --name se-lab-standard -p 127.0.0.1:8086:8080 se-lab:standard
curl -fsS http://localhost:8086/health
docker scout quickview se-lab:standard

docker build -f Dockerfile.cg -t se-lab:cg .
docker run -d --rm --name se-lab-cg -p 127.0.0.1:8087:8080 se-lab:cg
curl -fsS http://localhost:8087/health
docker scout quickview se-lab:cg
```

Ports 8086/8087 chosen to avoid the Lab 2 ports. Tags and vulnerability data change; new scans may differ.
