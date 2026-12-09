# Lab 5 – signatures

Commands from the original notes grouped into repeatable scripts (not the original local files). Run from this directory. Needs cosign, crane and jq.

```bash
bash verify-base.sh
bash sign-local.sh
```

Each script ends with a negative control expected to fail. Check the actual error. The second requires both Lab 2 images and a local-only registry. Keys and generated JSON are ignored; never commit private keys. No production trust policy or public transparency log for the local signing test. Hosted CI workflow already exists under .github/workflows.
