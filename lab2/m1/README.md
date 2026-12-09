# M1 dashboard reconstruction

Later dashboard code reused, with /dashboard alias and the M1 Flask/dateutil versions from the lab notes. The original M1 lockfile and exact original builder digest weren't recovered. Generate a new lockfile and requirements; this is not the original 8/9 verification result.

From this directory, authenticate using the procedure in ../README.md.

```bash
uv lock --no-cache
uv sync --locked --no-dev
chainctl libraries verify --detailed .venv/
uv export --locked --no-emit-project --no-dev -o requirements.txt
chainctl libraries update-hashes --parent=andreasson.co.uk --replace requirements.txt

docker build --platform linux/arm64 --secret id=netrc,env=NETRC_CONTENTS -f Dockerfile.cg -t cg-lab2-dashboard:latest .
docker run -d --rm --name cg-lab2-dashboard -p 127.0.0.1:8085:8080 cg-lab2-dashboard:latest
curl -fsS http://localhost:8085/health
```
